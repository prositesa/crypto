from pathlib import Path
import hashlib
import json

out = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-ej-existing-20261104')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
source_name = 'src/trader/execution/ejournal.py'
source = (work / source_name).read_text(encoding='utf-8')
assert hashlib.sha256((work / source_name).read_bytes()).hexdigest() == '4ae5784d4c84fda6d8e4aec4bc1b4661fecea34e65880e1e7f566e14636a4239'
source = source.replace('    def acquire(self, name: str) -> int:\n        descriptor = self.file(name, os.O_RDWR | os.O_CREAT)\n', '    def acquire(self, name: str, *, existing_only: bool = False) -> int:\n        if type(existing_only) is not bool:\n            raise ValueError("journal native open mode required")\n        descriptor = self.file(name, os.O_RDWR | (0 if existing_only else os.O_CREAT))\n')
source = source.replace('        spare_files: int,\n    ) -> None:\n        if type(boot_id)', '        spare_files: int,\n        existing_only: bool = False,\n    ) -> None:\n        if type(existing_only) is not bool:\n            raise ValueError("journal native open mode required")\n        if type(boot_id)', 1)
source = source.replace('            self._lock = self._directory.acquire(".journal.lock")\n            self._file = self._open_active()\n            self._reload()\n            self._prepare_spares()\n', '            self._lock = self._directory.acquire(".journal.lock", existing_only=existing_only)\n            self._file = (\n                self._directory.file(self.file_name, os.O_RDWR)\n                if existing_only\n                else self._open_active()\n            )\n            self._reload()\n            if existing_only:\n                self._verify_spares()\n            else:\n                self._prepare_spares()\n', 1)
anchor = '    def _prepare_spares(self) -> None:\n'
new = '''    def _verify_spares(self) -> None:
        """Existing-only ownership never creates, reallocates or promotes a spare."""
        for index in range(self.spare_files):
            name = f".spare-{index}.ejl"
            descriptor = self._directory.file(name, os.O_RDONLY)
            try:
                self._check_spare(_read_file(self._directory, name, descriptor, self.capacity))
            finally:
                os.close(descriptor)
        self.spares_ready = True

'''
assert source.count(anchor) == 1
source = source.replace(anchor, new + anchor)
candidate = out / 'files' / source_name
candidate.parent.mkdir(parents=True)
candidate.write_text(source, encoding='utf-8')
test = '''"""Actual E5 existing-only files/flock/FD behavior; boot and Clock are unit DATA.

No automatic safety initialization, kernel boot approval or dispatch capability.
"""

import hashlib
import os
from pathlib import Path
from typing import cast

import pytest

from tests.unit.execution.test_ejournal import safety_record
from trader.execution.ejournal import EmergencyJournal
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import SinkFailureError


def open_journal(directory: Path, *, existing_only: bool = False) -> EmergencyJournal:
    return EmergencyJournal(
        directory,
        "native-existing-DATA",
        ManualClock(1_000_000_000),
        owner_uid=os.geteuid(),
        prealloc_mb=1,
        spare_files=1,
        existing_only=existing_only,
    )


def inventory(directory: Path) -> dict[str, tuple[object, ...]]:
    result = {}
    for path in directory.iterdir():
        info = path.lstat()
        result[path.name] = (
            info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns,
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None,
        )
    return result


def private(tmp_path: Path) -> Path:
    directory = tmp_path / "emergency"
    directory.mkdir(mode=0o700)
    return directory


def test_existing_reopen_keeps_original_inode_bytes_chain_and_sent_fact(tmp_path: Path) -> None:
    directory = private(tmp_path)
    first = open_journal(directory)
    record = safety_record()
    first.reserve(record)
    assert first.claim_sent(record)
    first.close()
    before = inventory(directory)
    owner = open_journal(directory, existing_only=True)
    try:
        assert owner.handed(record.key)
        assert not owner.claim_sent(record)
        assert owner.spares_ready
        assert inventory(directory) == before
    finally:
        owner.close()
    assert inventory(directory) == before


@pytest.mark.parametrize("missing", ["native-existing-DATA.ejl", ".journal.lock", ".spare-0.ejl"])
def test_missing_existing_file_is_not_recreated_and_failed_owner_releases_lock(
    tmp_path: Path, missing: str
) -> None:
    directory = private(tmp_path)
    open_journal(directory).close()
    (directory / missing).unlink()
    before = inventory(directory)
    with pytest.raises(SinkFailureError, match="EMERGENCY_JOURNAL_UNAVAILABLE"):
        open_journal(directory, existing_only=True)
    assert inventory(directory) == before
    assert not (directory / missing).exists()
    # Default E5 creation remains explicit and usable after the failed owner.
    open_journal(directory).close()
    open_journal(directory, existing_only=True).close()


@pytest.mark.parametrize("damage", ["active-empty", "spare-empty", "spare-byte", "mode", "alias"])
def test_invalid_existing_state_is_not_reallocated_or_repaired(tmp_path: Path, damage: str) -> None:
    directory = private(tmp_path)
    open_journal(directory).close()
    active, spare = directory / "native-existing-DATA.ejl", directory / ".spare-0.ejl"
    if damage == "active-empty":
        active.write_bytes(b"")
    elif damage == "spare-empty":
        spare.write_bytes(b"")
    elif damage == "spare-byte":
        with spare.open("r+b") as stream:
            stream.write(b"!")
    elif damage == "mode":
        active.chmod(0o644)
    else:
        os.link(active, directory / "alias")
    before = inventory(directory)
    with pytest.raises(SinkFailureError, match="EMERGENCY_JOURNAL_UNAVAILABLE"):
        open_journal(directory, existing_only=True)
    assert inventory(directory) == before
    # An independent native fd/flock can be acquired after partial failure.
    import fcntl  # noqa: PLC0415 -- Native lock observation after the failed owner.

    fd = os.open(directory / ".journal.lock", os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)


def test_existing_owner_keeps_exclusive_native_flock(tmp_path: Path) -> None:
    directory = private(tmp_path)
    first = open_journal(directory)
    try:
        before = inventory(directory)
        with pytest.raises(SinkFailureError, match="EMERGENCY_JOURNAL_UNAVAILABLE"):
            open_journal(directory, existing_only=True)
        assert inventory(directory) == before
        assert first.spares_ready
    finally:
        first.close()
    open_journal(directory, existing_only=True).close()


def test_existing_path_performs_no_create_fallocate_or_fsync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private(tmp_path)
    open_journal(directory).close()
    before = inventory(directory)
    real_open = os.open
    flags_seen: list[int] = []

    def observe_open(path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        flags_seen.append(flags)
        assert not flags & os.O_CREAT
        return real_open(path, flags, mode, dir_fd=dir_fd)

    def no_allocate(_fd: int, _offset: int, _length: int) -> None:
        raise AssertionError("existing-only path must not allocate")

    def no_fsync(_fd: int) -> None:
        raise AssertionError("existing-only ownership must not repair or sync")

    monkeypatch.setattr(os, "open", observe_open)
    monkeypatch.setattr(os, "posix_fallocate", no_allocate)
    monkeypatch.setattr(os, "fsync", no_fsync)
    owner = open_journal(directory, existing_only=True)
    owner.close()
    assert flags_seen
    assert inventory(directory) == before


@pytest.mark.parametrize("value", [None, 1, "true"])
def test_open_mode_requires_native_bool_before_any_file(tmp_path: Path, value: object) -> None:
    directory = private(tmp_path)
    with pytest.raises(ValueError, match="native open mode"):
        open_journal(directory, existing_only=cast("bool", value))
    assert list(directory.iterdir()) == []
'''
test_name = 'tests/unit/execution/test_ejournal_existing.py'
candidate = out / 'files' / test_name
candidate.parent.mkdir(parents=True)
candidate.write_text(test, encoding='utf-8')
pins = {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in (source_name, 'src/trader_domain/exec_journal.py', 'tests/unit/execution/test_ejournal.py', 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock')}
(out / 'readonly-input-pins.json').write_text(json.dumps({'basis': '34e2689d Root actual execution source unchanged', 'scope': 'P5a370 E5/E13/E16/E17 AM3 AM5 QSI3A3 unchanged', 'sha256': pins}, indent=2) + '\n', encoding='utf-8')
print('Two candidate files written in cache only; no execution.')
