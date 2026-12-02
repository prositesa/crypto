"""FN24 durable power record: strict codec, atomic fsynced writer, refusing reader.

Each control runs the real subject on a concrete input, and each named mutant of the subject
(built from its own source text) turns its control RED. The codec and the mutant-construction
tests run on any host; everything that needs POSIX directory descriptors is Linux only.
"""

import errno
import importlib.util
import os
import stat
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from trader.sys.power import alive
from trader.sys.power.alive import (
    ALIVE_JSON_NAME,
    MAX_POWER_ALIVE_BYTES,
    PowerAlive,
    PowerAliveError,
    decode_power_alive,
)
from trader_domain.canonical_json import CanonicalJsonError

BOOT = "123e4567-e89b-12d3-a456-426614174000"
CANONICAL = (
    b'{"boot_id":"123e4567-e89b-12d3-a456-426614174000",'
    b'"ts_mono_ns":50000000000,"ts_utc_ns":1800000000000000000,"v":1}'
)
linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX directory descriptors, O_NOFOLLOW and owner checks"
)

# Each mutant is the subject's own source with exact text replaced; every old text must occur
# exactly once, so a refactoring that moves a guard fails here instead of emptying a mutant.
MUTANT_READER_NONE_ON_ANY_ERROR = (
    (
        "    except FileNotFoundError:\n        return None\n",
        "    except OSError:\n        return None\n",
    ),
)
MUTANT_READER_SKIPS_IDENTITY = (
    (
        "            if _identity(before) != _identity(current):\n",
        "            if False:\n",
    ),
)
MUTANT_WRITER_SKIPS_IDENTITY = (
    (
        (
            "            os.fsync(opened)\n"
            "            self._sync_failed = False\n"
            "            self._parent()\n"
            "            self._target(fd)\n"
            "            self._own_temp(fd, name, written)\n"
        ),
        "            os.fsync(opened)\n            self._sync_failed = False\n",
    ),
)
MUTANT_WRITER_IN_PLACE = (
    (
        '        name = f".{ALIVE_JSON_NAME}.{os.getpid()}.{self._sequence}"\n',
        "        name = ALIVE_JSON_NAME\n",
    ),
    (
        "os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW",
        "os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW",
    ),
    ("            os.replace(name, ALIVE_JSON_NAME, src_dir_fd=fd, dst_dir_fd=fd)\n", ""),
    ("                    os.unlink(name, dir_fd=fd)\n", "                    pass\n"),
)
MUTANTS = {
    "reader_none_on_any_error": MUTANT_READER_NONE_ON_ANY_ERROR,
    "reader_skips_identity": MUTANT_READER_SKIPS_IDENTITY,
    "writer_skips_identity": MUTANT_WRITER_SKIPS_IDENTITY,
    "writer_in_place": MUTANT_WRITER_IN_PLACE,
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(alive.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


def write_mutant(name: str, directory: Path) -> Path:
    path = directory / f"alive_mutant_{name}.py"
    path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
    return path


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"alive_mutant_{name}"
        spec = importlib.util.spec_from_file_location(module_name, write_mutant(name, home))
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        loaded.append(module_name)
        spec.loader.exec_module(module)
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


def _data(tmp_path: Path) -> Path:
    directory = tmp_path / "data"
    directory.mkdir(mode=0o700)
    return directory


def _record(module: ModuleType, stamp: int) -> PowerAlive:
    record: PowerAlive = module.PowerAlive(v=1, boot_id=BOOT, ts_utc_ns=stamp, ts_mono_ns=stamp + 7)
    return record


def names(directory: Path) -> list[str]:
    return sorted(entry.name for entry in directory.iterdir())


def _plant(path: Path, payload: bytes, mode: int = 0o600) -> None:
    path.write_bytes(payload)
    path.chmod(mode)


def _cause(payload: bytes) -> BaseException | None:
    with pytest.raises(PowerAliveError) as refused:
        decode_power_alive(payload)
    return refused.value.__cause__


def _validation(payload: bytes) -> tuple[str, tuple[int | str, ...]]:
    cause = _cause(payload)
    assert isinstance(cause, ValidationError), cause
    (error,) = cause.errors()
    return error["type"], error["loc"]


# --- the record and its codec (any host) --------------------------------------------------------


def test_the_record_has_one_canonical_byte_form_and_round_trips() -> None:
    record = PowerAlive(
        v=1, boot_id=BOOT, ts_utc_ns=1_800_000_000_000_000_000, ts_mono_ns=50_000_000_000
    )
    assert record.to_bytes() == CANONICAL
    assert decode_power_alive(CANONICAL) == record
    assert ALIVE_JSON_NAME == "alive.json"
    assert MAX_POWER_ALIVE_BYTES == 1024
    assert len(CANONICAL) < 1024


def test_the_record_is_frozen_and_strict_at_construction() -> None:
    record = PowerAlive(v=1, boot_id=BOOT, ts_utc_ns=1, ts_mono_ns=2)
    with pytest.raises(ValidationError, match="frozen"):
        record.ts_utc_ns = 5  # type: ignore[misc]
    for bad in (
        {"v": 2},
        {"v": True},
        {"v": "1"},
        {"boot_id": BOOT.upper()},
        {"boot_id": BOOT + "\n"},
        {"boot_id": 7},
        {"ts_utc_ns": -1},
        {"ts_utc_ns": True},
        {"ts_mono_ns": "2"},
        {"ts_mono_ns": 2**63},
    ):
        fields: dict[str, object] = {"v": 1, "boot_id": BOOT, "ts_utc_ns": 1, "ts_mono_ns": 2}
        fields.update(bad)
        with pytest.raises(ValidationError):
            PowerAlive.model_validate(fields)
    with pytest.raises(ValidationError, match="Field required"):
        PowerAlive.model_validate({"boot_id": BOOT, "ts_utc_ns": 1, "ts_mono_ns": 2})


def test_decode_refuses_every_byte_form_but_the_canonical_one() -> None:
    for spaced in (CANONICAL + b"\n", b" " + CANONICAL, CANONICAL.replace(b",", b", ", 1)):
        with pytest.raises(PowerAliveError, match="not canonical JSON") as refused:
            decode_power_alive(spaced)
        assert refused.value.__cause__ is None
    reordered = b'{"v":1,' + CANONICAL[1:].replace(b',"v":1}', b"}")
    with pytest.raises(PowerAliveError, match="not canonical JSON"):
        decode_power_alive(reordered)
    with pytest.raises(TypeError, match="native bytes"):
        decode_power_alive(bytearray(CANONICAL))  # type: ignore[arg-type]


def test_decode_refuses_unknown_missing_and_wrong_fields_by_their_own_guard() -> None:
    assert _validation(CANONICAL[:-1] + b',"x":1}') == ("extra_forbidden", ("x",))
    assert _validation(CANONICAL.replace(b'"v":1', b'"v":2')) == ("value_error", ("v",))
    assert _validation(CANONICAL.replace(b'"v":1', b'"v":true')) == ("value_error", ("v",))
    assert _validation(CANONICAL.replace(b',"v":1', b"")) == ("missing", ("v",))
    assert _validation(CANONICAL.replace(b"123e4567", b"123E4567")) == (
        "value_error",
        ("boot_id",),
    )
    assert _validation(CANONICAL.replace(b"50000000000", b"-5")) == (
        "greater_than_equal",
        ("ts_mono_ns",),
    )
    assert _validation(b"[]") == ("model_type", ())
    for broken in (
        b"",
        CANONICAL[:-1],
        CANONICAL.replace(b"50000000000", b"5.0"),
        CANONICAL[:-1] + b',"v":1}',
        b"\xef\xbb\xbf" + CANONICAL,
    ):
        assert isinstance(_cause(broken), CanonicalJsonError), broken


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_every_mutant_changes_the_subject_once_and_still_loads(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    source = mutated_source(MUTANTS[name])
    assert source != mutated_source(())
    module = mutant(name)
    record = _record(module, 5)
    assert module.decode_power_alive(record.to_bytes()) == record
    assert module.ALIVE_JSON_NAME == ALIVE_JSON_NAME


# --- controls: each takes the subject module, so a mutant can be put in its place ---------------


def _control_round_trip(module: ModuleType, directory: Path) -> None:
    owner = os.geteuid()
    assert module.read_power_alive(directory, owner_uid=owner) is None
    recorder = module.AliveRecorder(directory)
    for stamp in (10, 11, 12):
        record = _record(module, stamp)
        recorder.write(record)
        assert module.read_power_alive(directory, owner_uid=owner) == record
        assert names(directory) == [ALIVE_JSON_NAME]
        info = (directory / ALIVE_JSON_NAME).lstat()
        assert stat.S_ISREG(info.st_mode)
        assert (stat.S_IMODE(info.st_mode), info.st_nlink, info.st_uid) == (0o600, 1, owner)
        assert (directory / ALIVE_JSON_NAME).read_bytes() == record.to_bytes()
    recorder.close()
    recorder.close()
    with pytest.raises(module.PowerAliveError, match="closed"):
        recorder.write(_record(module, 13))
    assert module.read_power_alive(directory, owner_uid=owner) == _record(module, 12)


def _control_symlink(module: ModuleType, directory: Path) -> None:
    victim = directory / "victim"
    _plant(victim, CANONICAL)
    for target in (victim, directory / "nowhere"):
        (directory / ALIVE_JSON_NAME).symlink_to(target)
        with pytest.raises(OSError, match="symbolic links") as refused:
            module.read_power_alive(directory, owner_uid=os.geteuid())
        assert refused.value.errno == errno.ELOOP
        (directory / ALIVE_JSON_NAME).unlink()
    assert victim.read_bytes() == CANONICAL


def _control_replaced_during_read(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = directory / ALIVE_JSON_NAME
    _plant(record, CANONICAL)
    original = module._read

    def replaced(descriptor: int) -> bytes:
        payload: bytes = original(descriptor)
        fresh = directory / "fresh"
        _plant(fresh, CANONICAL)
        fresh.replace(record)
        return payload

    monkeypatch.setattr(module, "_read", replaced)
    with pytest.raises(module.PowerAliveError, match="replaced during the read"):
        module.read_power_alive(directory, owner_uid=os.geteuid())


def _control_target_swapped_before_replace(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = module.AliveRecorder(directory)
    first = _record(module, 20)
    recorder.write(first)
    foreign = _record(module, 99).to_bytes()
    real_fsync = os.fsync
    calls: list[int] = []

    def swap_then_sync(descriptor: int) -> None:
        calls.append(descriptor)
        if len(calls) == 1:
            planted = directory / "planted"
            _plant(planted, foreign)
            planted.replace(directory / ALIVE_JSON_NAME)
        real_fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", swap_then_sync)
        with pytest.raises(module.PowerAliveError, match="power record identity changed"):
            recorder.write(_record(module, 21))
    assert len(calls) == 1
    assert names(directory) == [ALIVE_JSON_NAME]
    assert (directory / ALIVE_JSON_NAME).read_bytes() == foreign
    recorder.close()


def _control_failed_file_fsync_keeps_the_previous_record(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = module.AliveRecorder(directory)
    first = _record(module, 30)
    recorder.write(first)
    calls: list[int] = []

    def refuse(descriptor: int) -> None:
        calls.append(descriptor)
        raise OSError(errno.EIO, "injected fsync failure")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse)
        with pytest.raises(OSError, match="injected fsync failure"):
            recorder.write(_record(module, 31))
    assert len(calls) == 1, "an fsync is never retried"
    stored = module.read_power_alive(directory, owner_uid=os.geteuid())
    assert stored is not None
    assert stored.ts_utc_ns == first.ts_utc_ns, "the failed write replaced the record"
    assert stored == first
    assert len(names(directory)) == 2, "a failed fsync must leave its temporary file untouched"
    before = names(directory)
    with pytest.raises(module.PowerAliveError, match="failed fsync"):
        recorder.write(_record(module, 32))
    assert names(directory) == before
    assert module.read_power_alive(directory, owner_uid=os.geteuid()) == first
    recorder.close()


# --- the controls on the real subject (Linux) ---------------------------------------------------


@linux_only
def test_a_written_record_is_read_back_and_replaced_atomically(tmp_path: Path) -> None:
    _control_round_trip(alive, _data(tmp_path))


@linux_only
def test_the_reader_returns_none_only_when_the_record_is_absent(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) is None
    with pytest.raises(FileNotFoundError):
        alive.read_power_alive(tmp_path / "missing", owner_uid=os.geteuid())
    with pytest.raises(ValueError, match="owner_uid"):
        alive.read_power_alive(directory, owner_uid=-1)
    with pytest.raises(ValueError, match="owner_uid"):
        alive.read_power_alive(directory, owner_uid=True)


@linux_only
def test_the_reader_refuses_a_symlink_without_reading_its_target(tmp_path: Path) -> None:
    _control_symlink(alive, _data(tmp_path))


@linux_only
def test_mutant_none_on_any_error_turns_the_symlink_control_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_symlink(mutant("reader_none_on_any_error"), _data(tmp_path))


@linux_only
def test_the_reader_refuses_hard_links_and_foreign_modes(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    victim = directory / "victim"
    _plant(victim, CANONICAL)
    os.link(victim, directory / ALIVE_JSON_NAME)
    with pytest.raises(PowerAliveError, match="private regular file"):
        alive.read_power_alive(directory, owner_uid=os.geteuid())
    victim.unlink()
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == decode_power_alive(
        CANONICAL
    )
    for mode in (0o644, 0o640, 0o700, 0o400):
        (directory / ALIVE_JSON_NAME).chmod(mode)
        with pytest.raises(PowerAliveError, match="private regular file"):
            alive.read_power_alive(directory, owner_uid=os.geteuid())
    (directory / ALIVE_JSON_NAME).chmod(0o600)
    with pytest.raises(PowerAliveError, match="not foreign-writable"):
        alive.read_power_alive(directory, owner_uid=os.geteuid() + 1)


@linux_only
def test_reader_and_recorder_require_a_canonical_owned_private_directory(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    _plant(directory / ALIVE_JSON_NAME, CANONICAL)
    alias = tmp_path / "alias"
    alias.symlink_to(directory, target_is_directory=True)
    with pytest.raises(PowerAliveError, match="canonical"):
        alive.read_power_alive(alias, owner_uid=os.geteuid())
    with pytest.raises(PowerAliveError, match="canonical"):
        alive.AliveRecorder(alias)
    for writable in (0o720, 0o702, 0o777):
        directory.chmod(writable)
        try:
            with pytest.raises(PowerAliveError, match="not foreign-writable"):
                alive.read_power_alive(directory, owner_uid=os.geteuid())
            with pytest.raises(PowerAliveError, match="not foreign-writable"):
                alive.AliveRecorder(directory)
        finally:
            directory.chmod(0o700)
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == decode_power_alive(
        CANONICAL
    )
    with pytest.raises(NotADirectoryError):
        alive.AliveRecorder(directory / ALIVE_JSON_NAME)


@linux_only
def test_the_recorder_refuses_a_directory_made_foreign_writable_after_it_opened(
    tmp_path: Path,
) -> None:
    directory = _data(tmp_path)
    recorder = alive.AliveRecorder(directory)
    recorder.write(_record(alive, 40))
    directory.chmod(0o720)
    try:
        with pytest.raises(PowerAliveError, match="not foreign-writable"):
            recorder.write(_record(alive, 41))
    finally:
        directory.chmod(0o700)
    moved = tmp_path / "moved"
    directory.rename(moved)
    directory.mkdir(mode=0o700)
    with pytest.raises(PowerAliveError, match="directory identity changed"):
        recorder.write(_record(alive, 42))
    recorder.close()
    assert names(directory) == []
    assert alive.read_power_alive(moved, owner_uid=os.geteuid()) == _record(alive, 40)


@linux_only
def test_the_reader_refuses_a_fifo_without_waiting_on_it(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    fifo = directory / ALIVE_JSON_NAME
    os.mkfifo(fifo, 0o600)
    outcome: list[BaseException | PowerAlive | None] = []

    def attempt() -> None:
        try:
            outcome.append(alive.read_power_alive(directory, owner_uid=os.geteuid()))
        except BaseException as error:  # noqa: BLE001 - the outcome is asserted below
            outcome.append(error)

    reader = threading.Thread(target=attempt, daemon=True)
    reader.start()
    reader.join(5)
    if reader.is_alive():  # release the blocked open before failing
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
        reader.join(5)
        pytest.fail("read_power_alive blocked on a FIFO in place of the record")
    (error,) = outcome
    assert isinstance(error, PowerAliveError), error
    assert "private regular file" in str(error)


@linux_only
def test_the_reader_bounds_the_size_and_validates_the_stored_bytes(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    record = directory / ALIVE_JSON_NAME
    _plant(record, b"x" * (MAX_POWER_ALIVE_BYTES + 1))
    with pytest.raises(PowerAliveError, match="size bound"):
        alive.read_power_alive(directory, owner_uid=os.geteuid())
    _plant(record, b" " * (MAX_POWER_ALIVE_BYTES - len(CANONICAL)) + CANONICAL)
    with pytest.raises(PowerAliveError, match="not canonical JSON"):
        alive.read_power_alive(directory, owner_uid=os.geteuid())
    for payload, guard in (
        (CANONICAL + b"\n", "not canonical JSON"),
        (CANONICAL[:-1] + b',"x":1}', "strict versioned record"),
        (CANONICAL.replace(b'"v":1', b'"v":2'), "strict versioned record"),
        (CANONICAL.replace(b"123e4567", b"123E4567"), "strict versioned record"),
        (b"", "strict versioned record"),
    ):
        _plant(record, payload)
        with pytest.raises(PowerAliveError, match=guard):
            alive.read_power_alive(directory, owner_uid=os.geteuid())
    _plant(record, CANONICAL)
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == decode_power_alive(
        CANONICAL
    )


@linux_only
def test_the_reader_refuses_a_record_replaced_during_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_replaced_during_read(alive, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_reader_without_identity_recheck_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    # Overlapping guard (lesson 46): unlinking the old inode also changes its ctime, so on a
    # filesystem with fine timestamps the mutant is refused as "changed during the read" instead.
    # Either way the control is RED: nothing raised, or not the identity refusal it pins.
    with pytest.raises((pytest.fail.Exception, AssertionError)) as red:
        _control_replaced_during_read(mutant("reader_skips_identity"), _data(tmp_path), monkeypatch)
    assert "DID NOT RAISE" in str(red.value) or "changed during the read" in str(red.value)


@linux_only
def test_the_reader_refuses_a_record_changed_during_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _data(tmp_path)
    record = directory / ALIVE_JSON_NAME
    _plant(record, CANONICAL)
    original = alive._read

    def appended(descriptor: int) -> bytes:
        payload = original(descriptor)
        with record.open("ab") as stream:
            stream.write(b" ")
        return payload

    monkeypatch.setattr(alive, "_read", appended)
    with pytest.raises(PowerAliveError, match="changed during the read"):
        alive.read_power_alive(directory, owner_uid=os.geteuid())


@linux_only
def test_the_recorder_refuses_a_target_swapped_between_fsync_and_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_target_swapped_before_replace(alive, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_writer_without_identity_recheck_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_target_swapped_before_replace(
            mutant("writer_skips_identity"), _data(tmp_path), monkeypatch
        )


@linux_only
def test_the_recorder_refuses_a_foreign_record_and_a_lost_record(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    record = directory / ALIVE_JSON_NAME
    _plant(record, CANONICAL, 0o644)
    recorder = alive.AliveRecorder(directory)
    with pytest.raises(PowerAliveError, match="private regular file"):
        recorder.write(_record(alive, 50))
    assert names(directory) == [ALIVE_JSON_NAME]
    record.chmod(0o600)
    recorder.write(_record(alive, 51))
    record.unlink()
    with pytest.raises(PowerAliveError, match="disappeared"):
        recorder.write(_record(alive, 52))
    assert names(directory) == []
    with pytest.raises(TypeError, match="native PowerAlive"):
        recorder.write(_record(alive, 53).model_dump())  # type: ignore[arg-type]
    recorder.close()


@linux_only
def test_a_failed_file_fsync_is_not_retried_and_keeps_the_previous_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_failed_file_fsync_keeps_the_previous_record(alive, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_in_place_writer_turns_the_failed_fsync_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    with pytest.raises(AssertionError, match="the failed write replaced the record"):
        _control_failed_file_fsync_keeps_the_previous_record(
            mutant("writer_in_place"), _data(tmp_path), monkeypatch
        )


@linux_only
def test_a_failed_directory_fsync_is_not_retried_and_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _data(tmp_path)
    recorder = alive.AliveRecorder(directory)
    recorder.write(_record(alive, 60))
    real_fsync = os.fsync
    calls: list[int] = []

    def refuse_second(descriptor: int) -> None:
        calls.append(descriptor)
        if len(calls) == 2:
            raise OSError(errno.EIO, "injected directory fsync failure")
        real_fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse_second)
        with pytest.raises(OSError, match="injected directory fsync failure"):
            recorder.write(_record(alive, 61))
    assert len(calls) == 2
    assert names(directory) == [ALIVE_JSON_NAME]
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == _record(alive, 61)
    with pytest.raises(alive.PowerAliveError, match="failed fsync"):
        recorder.write(_record(alive, 62))
    assert len(calls) == 2
    recorder.close()


@linux_only
def test_a_refused_or_short_write_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _data(tmp_path)
    recorder = alive.AliveRecorder(directory)
    recorder.write(_record(alive, 70))
    real_write = os.write
    sizes: list[int] = []

    def short(descriptor: int, data: bytes) -> int:
        sizes.append(len(data))
        return real_write(descriptor, data[:7])

    with monkeypatch.context() as patch:
        patch.setattr(os, "write", short)
        recorder.write(_record(alive, 71))
    assert len(sizes) > 1
    assert sizes == sorted(sizes, reverse=True)
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == _record(alive, 71)

    def refuse(descriptor: int, data: bytes) -> int:
        del descriptor, data
        return 0

    with monkeypatch.context() as patch:
        patch.setattr(os, "write", refuse)
        with pytest.raises(OSError, match="power record write refused"):
            recorder.write(_record(alive, 72))
    assert names(directory) == [ALIVE_JSON_NAME]
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == _record(alive, 71)
    recorder.close()


@linux_only
def test_a_fresh_recorder_starts_cleanly_over_leftover_temporary_files(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    _plant(directory / ALIVE_JSON_NAME, CANONICAL)
    _plant(directory / "keep.txt", b"not ours")
    _plant(directory / ".alive.json.123.4", b'{"boot_id":')
    _plant(directory / f".alive.json.{os.getpid()}.1", b"")
    (directory / ".alive.json.5.5").symlink_to(directory / "keep.txt")
    _plant(directory / ".alive.json.5.x", b"not a temporary name")
    recorder = alive.AliveRecorder(directory)
    assert names(directory) == [".alive.json.5.x", ALIVE_JSON_NAME, "keep.txt"]
    assert (directory / "keep.txt").read_bytes() == b"not ours"
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == decode_power_alive(
        CANONICAL
    )
    recorder.write(_record(alive, 80))
    assert alive.read_power_alive(directory, owner_uid=os.geteuid()) == _record(alive, 80)
    recorder.close()
    (directory / ".alive.json.9.9").mkdir()
    with pytest.raises(PowerAliveError, match="temporary name is a directory"):
        alive.AliveRecorder(directory)
