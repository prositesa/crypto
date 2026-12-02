"""The generic private-record writer and reader: atomic, fsynced, refusing, and kill -9 safe.

Each control runs the real subject on a concrete input, and each named mutant of the subject
(built from its own source text, every replacement applied exactly once, and built before the
block that expects its RED) turns its control RED. The spec, its derived temporary names and the
mutant-construction tests run on any host; everything that needs POSIX directory descriptors,
sessions and SIGKILL is Linux only. In the kill loop a child in its own session parks at one
chosen call of the writer, the parent kills the whole
session there, and the reader must then return a whole record not older than the last
acknowledged write.
"""

import contextlib
import errno
import importlib.util
import os
import random
import re
import selectors
import signal
import stat
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.power import private_record
from trader.sys.power.private_record import (
    PrivateRecordError,
    PrivateRecordWriter,
    RecordSpec,
    read_private_record,
    temp_name,
)

linux_only = pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX directory descriptors, sessions and SIGKILL"
)

NAME = "probe.json"
TEMP = re.compile(r"\.probe\.json\.[0-9]+\.[0-9]+")
"""The test's own oracle of the temporary names, written out independently of the subject."""
MAX_BYTES = 64
SPEC = RecordSpec(name=NAME, max_bytes=MAX_BYTES)
RECORD = re.compile(rb"n=[0-9]{20}")
OTHER_RECORD = "crashes.json"
OTHER_FILES = {
    "alive.json": b"another record",
    ".alive.json.1.1": b"another record's live temporary file",
    "crashes.json.1": b"a name that is no temporary name of any record",
}
"""What a writer of crashes.json finds beside it and must leave untouched."""
NOT_CRASHES_TEMP = (
    "crashes.json",
    "alive.json",
    ".alive.json.1.1",
    "crashes.json.1",
    ".crashes.json",
    ".crashes.json.1",
    ".crashes.json.1.2.3",
    ".crashesxjson.1.2",
    "x.crashes.json.1.2",
    ".crashes.json.1.",
    ".crashes.json..1",
    ".crashes.json." + chr(0x0661) + ".2",  # an Arabic-Indic digit is not [0-9]
    ".crashes.json.1.2\n",
)

# Each mutant is the subject's own source with exact text replaced; every old text must occur
# exactly once, so a refactoring that moves a guard fails here instead of emptying a mutant.
MUTANT_READER_NONE_ON_ANY_ERROR = (
    (
        "    except FileNotFoundError:\n        return None\n",
        "    except OSError:\n        return None\n",
    ),
)
MUTANT_WRITER_IN_PLACE = (
    (
        "        name = temp_name(target, os.getpid(), self._sequence)\n",
        "        name = target\n",
    ),
    (
        "os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW",
        "os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW",
    ),
    ("            os.replace(name, target, src_dir_fd=fd, dst_dir_fd=fd)\n", ""),
    ("                    os.unlink(name, dir_fd=fd)\n", "                    pass\n"),
)
MUTANT_TEMP_PATTERN_ANY_RECORD = (
    (
        '        return re.compile(re.escape(f".{self.name}.") + "[0-9]+[.][0-9]+")\n',
        '        return re.compile("[.]?[a-z0-9_.-]+[.][0-9]+(?:[.][0-9]+)?")\n',
    ),
)
"""The derived pattern widened to the temporary names of every record and more."""
MUTANT_WRITER_SKIPS_PARENT_RECHECK = (
    (
        (
            "            os.fsync(opened)\n"
            "            self._sync_failed = False\n"
            "            self._parent()\n"
        ),
        "            os.fsync(opened)\n            self._sync_failed = False\n",
    ),
)
MUTANT_WRITER_SKIPS_TARGET_RECHECK = (
    (
        "            self._parent()\n            self._target(fd)\n",
        "            self._parent()\n",
    ),
)
MUTANT_WRITER_SKIPS_TEMP_RECHECK = (("            self._own_temp(fd, name, written)\n", ""),)
MUTANT_DIRECTORY_FSYNC_RETRIED = (
    (
        "            os.fsync(fd)\n",
        (
            "            try:\n"
            "                os.fsync(fd)\n"
            "            except OSError:\n"
            "                os.fsync(fd)\n"
        ),
    ),
)
MUTANT_PREVIOUS_AFTER_DIRECTORY_FSYNC = (
    (
        "            self._previous = _identity(written)\n            os.fsync(fd)\n",
        "            os.fsync(fd)\n            self._previous = _identity(written)\n",
    ),
)
MUTANTS = {
    "reader_none_on_any_error": MUTANT_READER_NONE_ON_ANY_ERROR,
    "writer_in_place": MUTANT_WRITER_IN_PLACE,
    "temp_pattern_any_record": MUTANT_TEMP_PATTERN_ANY_RECORD,
    "writer_skips_parent_recheck": MUTANT_WRITER_SKIPS_PARENT_RECHECK,
    "writer_skips_target_recheck": MUTANT_WRITER_SKIPS_TARGET_RECHECK,
    "writer_skips_temp_recheck": MUTANT_WRITER_SKIPS_TEMP_RECHECK,
    "directory_fsync_retried": MUTANT_DIRECTORY_FSYNC_RETRIED,
    "previous_after_directory_fsync": MUTANT_PREVIOUS_AFTER_DIRECTORY_FSYNC,
}


def mutated_source(replacements: tuple[tuple[str, str], ...]) -> str:
    """The subject's source with each exact text replaced once."""
    source = Path(private_record.__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in replacements:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


def write_mutant(name: str, directory: Path) -> Path:
    path = directory / f"private_record_mutant_{name}.py"
    path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
    return path


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"private_record_mutant_{name}"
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


def _spec(module: ModuleType) -> RecordSpec:
    spec: RecordSpec = module.RecordSpec(name=NAME, max_bytes=MAX_BYTES)
    return spec


def payload(stamp: int) -> bytes:
    return b"n=%020d" % stamp


def names(directory: Path) -> list[str]:
    return sorted(entry.name for entry in directory.iterdir())


def _plant(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.write_bytes(data)
    path.chmod(mode)


@contextlib.contextmanager
def swap_after_file_fsync(
    monkeypatch: pytest.MonkeyPatch, swap: Callable[[], None]
) -> Iterator[list[int]]:
    """Run ``swap`` once, after the writer's file fsync returned and before its ``os.replace``."""
    real_fsync = os.fsync
    calls: list[int] = []

    def sync_then_swap(descriptor: int) -> None:
        real_fsync(descriptor)
        calls.append(descriptor)
        if len(calls) == 1:
            swap()

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", sync_then_swap)
        yield calls


# --- the spec and its derived temporary names (any host) ----------------------------------------


def test_the_spec_binds_a_plain_name_and_a_size_bound_and_derives_its_temporary_names() -> None:
    assert temp_name(NAME, 12, 3) == ".probe.json.12.3"
    assert TEMP.fullmatch(temp_name(NAME, 12, 3)) is not None
    assert SPEC.temp_pattern.pattern == re.escape(".probe.json.") + "[0-9]+[.][0-9]+"
    assert SPEC.max_bytes == MAX_BYTES
    for name in ("Probe.json", "a/b", "", ".probe", "x" * 65, 7):
        with pytest.raises(ValueError, match="plain lowercase file name"):
            RecordSpec(name=name, max_bytes=MAX_BYTES)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="temp_pattern"):
        RecordSpec(name=NAME, temp_pattern=TEMP, max_bytes=MAX_BYTES)  # type: ignore[call-arg]
    for size in (0, -1, 1024 * 1024 + 1, True, 1.0):
        with pytest.raises(ValueError, match="max_bytes"):
            RecordSpec(name=NAME, max_bytes=size)  # type: ignore[arg-type]
    assert RecordSpec(name=NAME, max_bytes=1024 * 1024).max_bytes == 1 << 20


def test_the_temporary_names_of_distinct_records_never_meet() -> None:
    records = ("alive.json", "crashes.json", "probe.json", "a", "a.1", "a.1.2", "crashes.json.1")
    for owner in records:
        pattern = RecordSpec(name=owner, max_bytes=MAX_BYTES).temp_pattern
        for other in records:
            assert pattern.fullmatch(other) is None, (owner, other)
            matched = pattern.fullmatch(temp_name(other, 7, 9)) is not None
            assert matched == (other == owner), (owner, other)


def test_reader_and_writer_refuse_a_spec_that_is_not_a_native_spec(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="native RecordSpec"):
        read_private_record(tmp_path, (NAME, MAX_BYTES), owner_uid=0)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native RecordSpec"):
        PrivateRecordWriter(tmp_path, None)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_every_mutant_changes_the_subject_once_and_still_loads(
    name: str, mutant: Callable[[str], ModuleType]
) -> None:
    source = mutated_source(MUTANTS[name])
    assert source != mutated_source(())
    module = mutant(name)
    assert _spec(module).name == NAME


def _control_temp_names_are_exactly_the_records_own(module: ModuleType) -> None:
    pattern = module.RecordSpec(name=OTHER_RECORD, max_bytes=MAX_BYTES).temp_pattern
    assert pattern.fullmatch(module.temp_name(OTHER_RECORD, 12, 3)) is not None
    for other in NOT_CRASHES_TEMP:
        assert pattern.fullmatch(other) is None, f"the crashes.json temp pattern matches {other!r}"


def test_the_temporary_pattern_matches_only_the_records_own_temporary_names() -> None:
    _control_temp_names_are_exactly_the_records_own(private_record)


def test_mutant_deriving_a_broader_temporary_pattern_turns_the_name_control_red(
    mutant: Callable[[str], ModuleType],
) -> None:
    module = mutant("temp_pattern_any_record")
    with pytest.raises(AssertionError, match=re.escape("matches '.alive.json.1.1'")):
        _control_temp_names_are_exactly_the_records_own(module)


# --- controls: each takes the subject module, so a mutant can be put in its place ---------------


def _control_round_trip(module: ModuleType, directory: Path) -> None:
    owner = os.geteuid()
    spec = _spec(module)
    assert module.read_private_record(directory, spec, owner_uid=owner) is None
    writer = module.PrivateRecordWriter(directory, spec)
    assert writer.read() is None
    for stamp in (10, 11, 12):
        writer.write(payload(stamp))
        assert module.read_private_record(directory, spec, owner_uid=owner) == payload(stamp)
        assert writer.read() == payload(stamp)
        assert names(directory) == [NAME]
        info = (directory / NAME).lstat()
        assert stat.S_ISREG(info.st_mode)
        assert (stat.S_IMODE(info.st_mode), info.st_nlink, info.st_uid) == (0o600, 1, owner)
    writer.close()
    writer.close()
    with pytest.raises(module.PrivateRecordError, match="closed"):
        writer.write(payload(13))
    assert module.read_private_record(directory, spec, owner_uid=owner) == payload(12)


def _control_symlink(module: ModuleType, directory: Path) -> None:
    victim = directory / "victim"
    _plant(victim, payload(1))
    for target in (victim, directory / "nowhere"):
        (directory / NAME).symlink_to(target)
        with pytest.raises(OSError, match="symbolic links") as refused:
            module.read_private_record(directory, _spec(module), owner_uid=os.geteuid())
        assert refused.value.errno == errno.ELOOP
        (directory / NAME).unlink()
    assert victim.read_bytes() == payload(1)


def _control_failed_file_fsync_keeps_the_previous_record(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = module.PrivateRecordWriter(directory, _spec(module))
    writer.write(payload(30))
    calls: list[int] = []

    def refuse(descriptor: int) -> None:
        calls.append(descriptor)
        raise OSError(errno.EIO, "injected fsync failure")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse)
        with pytest.raises(OSError, match="injected fsync failure"):
            writer.write(payload(31))
    assert len(calls) == 1, "an fsync is never retried"
    stored = module.read_private_record(directory, _spec(module), owner_uid=os.geteuid())
    assert stored == payload(30), "the failed write replaced the record"
    assert len(names(directory)) == 2, "a failed fsync must leave its temporary file untouched"
    before = names(directory)
    with pytest.raises(module.PrivateRecordError, match="failed fsync"):
        writer.write(payload(32))
    assert names(directory) == before
    assert writer.read() == payload(30)
    writer.close()


def _control_failed_directory_fsync_installs_the_new_record(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The documented outcome: raised, not retried, the NEW record installed and tracked."""
    writer = module.PrivateRecordWriter(directory, _spec(module))
    try:
        writer.write(payload(60))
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
                writer.write(payload(61))
        assert len(calls) == 2, "the directory fsync was retried"
        assert names(directory) == [NAME], "the failed write left a temporary file"
        stored = module.read_private_record(directory, _spec(module), owner_uid=os.geteuid())
        assert stored == payload(61), "the new record is not the installed one"
        assert writer.read() == payload(61)
        with pytest.raises(module.PrivateRecordError, match="failed fsync"):
            writer.write(payload(62))
        assert writer.read() == payload(61)
    finally:
        writer.close()


def _control_stale_removal_spares_other_records(module: ModuleType, directory: Path) -> None:
    for other, data in OTHER_FILES.items():
        _plant(directory / other, data)
    _plant(directory / f".{OTHER_RECORD}.7.8", b"n=")
    writer = module.PrivateRecordWriter(
        directory, module.RecordSpec(name=OTHER_RECORD, max_bytes=MAX_BYTES)
    )
    try:
        writer.write(payload(1))
    finally:
        writer.close()
    left = names(directory)
    assert left == sorted([*OTHER_FILES, OTHER_RECORD]), f"the writer left {left}"
    for other, data in OTHER_FILES.items():
        assert (directory / other).read_bytes() == data, other
    assert (directory / OTHER_RECORD).read_bytes() == payload(1)


def _control_directory_swapped_before_replace(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    moved = directory.with_name("moved")

    def swap() -> None:
        directory.rename(moved)
        directory.mkdir(mode=0o700)

    writer = module.PrivateRecordWriter(directory, _spec(module))
    try:
        writer.write(payload(20))
        with (
            swap_after_file_fsync(monkeypatch, swap) as calls,
            pytest.raises(
                module.PrivateRecordError, match=r"\Arecord directory identity changed\Z"
            ),
        ):
            writer.write(payload(21))
        assert len(calls) == 1, "the refused write reached the directory fsync"
    finally:
        writer.close()
    assert names(directory) == [], "a record was installed in the new directory"
    assert names(moved) == [NAME], "the refused write left a temporary file"
    assert (moved / NAME).read_bytes() == payload(20), "the refused write replaced the record"


def _control_target_swapped_before_replace(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def swap() -> None:
        _plant(directory / "planted", payload(99))
        (directory / "planted").replace(directory / NAME)

    writer = module.PrivateRecordWriter(directory, _spec(module))
    try:
        writer.write(payload(40))
        with (
            swap_after_file_fsync(monkeypatch, swap) as calls,
            pytest.raises(module.PrivateRecordError, match=r"\Arecord identity changed\Z"),
        ):
            writer.write(payload(41))
        assert len(calls) == 1, "the refused write reached the directory fsync"
    finally:
        writer.close()
    assert names(directory) == [NAME], "the refused write left a temporary file"
    assert (directory / NAME).read_bytes() == payload(99), "the swapped record was overwritten"


def _control_temp_swapped_before_replace(
    module: ModuleType, directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    swapped: list[str] = []

    def swap() -> None:
        (temp,) = (name for name in names(directory) if TEMP.fullmatch(name) is not None)
        _plant(directory / "planted", payload(98))
        (directory / "planted").replace(directory / temp)
        swapped.append(temp)

    writer = module.PrivateRecordWriter(directory, _spec(module))
    try:
        writer.write(payload(50))
        with (
            swap_after_file_fsync(monkeypatch, swap) as calls,
            pytest.raises(
                module.PrivateRecordError, match=r"\Arecord temporary file identity changed\Z"
            ),
        ):
            writer.write(payload(51))
        assert len(calls) == 1, "the refused write reached the directory fsync"
    finally:
        writer.close()
    assert len(swapped) == 1
    assert names(directory) == sorted([*swapped, NAME])
    assert (directory / NAME).read_bytes() == payload(50), (
        "the swapped temporary file was installed"
    )
    assert (directory / swapped[0]).read_bytes() == payload(98), "a file not its own was unlinked"


# --- the controls on the real subject and their mutants (Linux) ---------------------------------


@linux_only
def test_a_written_record_is_read_back_and_replaced_atomically(tmp_path: Path) -> None:
    _control_round_trip(private_record, _data(tmp_path))


@linux_only
def test_the_reader_returns_none_only_when_the_record_is_absent(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    assert read_private_record(directory, SPEC, owner_uid=os.geteuid()) is None
    with pytest.raises(FileNotFoundError):
        read_private_record(tmp_path / "missing", SPEC, owner_uid=os.geteuid())
    for owner in (-1, True):
        with pytest.raises(ValueError, match="owner_uid"):
            read_private_record(directory, SPEC, owner_uid=owner)


@linux_only
def test_the_reader_refuses_a_symlink_without_reading_its_target(tmp_path: Path) -> None:
    _control_symlink(private_record, _data(tmp_path))


@linux_only
def test_mutant_none_on_any_error_turns_the_symlink_control_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("reader_none_on_any_error")
    directory = _data(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_symlink(module, directory)


@linux_only
def test_the_reader_refuses_hard_links_foreign_modes_and_foreign_directories(
    tmp_path: Path,
) -> None:
    directory = _data(tmp_path)
    victim = directory / "victim"
    _plant(victim, payload(2))
    os.link(victim, directory / NAME)
    with pytest.raises(PrivateRecordError, match="private regular file"):
        read_private_record(directory, SPEC, owner_uid=os.geteuid())
    victim.unlink()
    assert read_private_record(directory, SPEC, owner_uid=os.geteuid()) == payload(2)
    for mode in (0o644, 0o640, 0o700, 0o400):
        (directory / NAME).chmod(mode)
        with pytest.raises(PrivateRecordError, match="private regular file"):
            read_private_record(directory, SPEC, owner_uid=os.geteuid())
    (directory / NAME).chmod(0o600)
    with pytest.raises(PrivateRecordError, match="not foreign-writable"):
        read_private_record(directory, SPEC, owner_uid=os.geteuid() + 1)
    alias = tmp_path / "alias"
    alias.symlink_to(directory, target_is_directory=True)
    with pytest.raises(PrivateRecordError, match="canonical"):
        read_private_record(alias, SPEC, owner_uid=os.geteuid())
    with pytest.raises(PrivateRecordError, match="canonical"):
        PrivateRecordWriter(alias, SPEC)
    directory.chmod(0o720)
    try:
        with pytest.raises(PrivateRecordError, match="not foreign-writable"):
            read_private_record(directory, SPEC, owner_uid=os.geteuid())
        with pytest.raises(PrivateRecordError, match="not foreign-writable"):
            PrivateRecordWriter(directory, SPEC)
    finally:
        directory.chmod(0o700)


@linux_only
def test_reader_and_writer_bound_the_size(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    _plant(directory / NAME, b"x" * (MAX_BYTES + 1))
    with pytest.raises(PrivateRecordError, match="size bound"):
        read_private_record(directory, SPEC, owner_uid=os.geteuid())
    _plant(directory / NAME, b"x" * MAX_BYTES)
    assert read_private_record(directory, SPEC, owner_uid=os.geteuid()) == b"x" * MAX_BYTES
    writer = PrivateRecordWriter(directory, SPEC)
    with pytest.raises(PrivateRecordError, match="size bound"):
        writer.write(b"y" * (MAX_BYTES + 1))
    with pytest.raises(TypeError, match="native bytes"):
        writer.write(bytearray(b"y"))  # type: ignore[arg-type]
    assert names(directory) == [NAME]
    assert writer.read() == b"x" * MAX_BYTES
    writer.close()


@linux_only
def test_a_failed_file_fsync_is_not_retried_and_keeps_the_previous_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_failed_file_fsync_keeps_the_previous_record(
        private_record, _data(tmp_path), monkeypatch
    )


@linux_only
def test_mutant_in_place_writer_turns_the_failed_fsync_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("writer_in_place")
    directory = _data(tmp_path)
    with pytest.raises(AssertionError, match="the failed write replaced the record"):
        _control_failed_file_fsync_keeps_the_previous_record(module, directory, monkeypatch)


@linux_only
def test_a_failed_directory_fsync_raises_unretried_with_the_new_record_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_failed_directory_fsync_installs_the_new_record(
        private_record, _data(tmp_path), monkeypatch
    )


@linux_only
def test_mutant_retrying_the_directory_fsync_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("directory_fsync_retried")
    directory = _data(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_failed_directory_fsync_installs_the_new_record(module, directory, monkeypatch)


@linux_only
def test_mutant_tracking_the_new_record_only_after_the_directory_fsync_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("previous_after_directory_fsync")
    directory = _data(tmp_path)
    with pytest.raises(module.PrivateRecordError, match=r"\Arecord identity changed\Z"):
        _control_failed_directory_fsync_installs_the_new_record(module, directory, monkeypatch)


@linux_only
def test_the_writer_refuses_a_directory_swapped_between_fsync_and_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_directory_swapped_before_replace(private_record, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_without_the_directory_recheck_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("writer_skips_parent_recheck")
    directory = _data(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_directory_swapped_before_replace(module, directory, monkeypatch)


@linux_only
def test_the_writer_refuses_a_record_swapped_between_fsync_and_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_target_swapped_before_replace(private_record, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_without_the_record_recheck_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("writer_skips_target_recheck")
    directory = _data(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_target_swapped_before_replace(module, directory, monkeypatch)


@linux_only
def test_the_writer_refuses_a_temporary_file_swapped_between_fsync_and_replace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _control_temp_swapped_before_replace(private_record, _data(tmp_path), monkeypatch)


@linux_only
def test_mutant_without_the_temporary_file_recheck_turns_its_control_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("writer_skips_temp_recheck")
    directory = _data(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _control_temp_swapped_before_replace(module, directory, monkeypatch)


@linux_only
def test_a_refused_write_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _data(tmp_path)
    writer = PrivateRecordWriter(directory, SPEC)
    writer.write(payload(70))

    def refuse(descriptor: int, data: bytes) -> int:
        del descriptor, data
        return 0

    with monkeypatch.context() as patch:
        patch.setattr(os, "write", refuse)
        with pytest.raises(OSError, match="record write refused"):
            writer.write(payload(71))
    assert names(directory) == [NAME]
    assert writer.read() == payload(70)
    writer.close()


@linux_only
def test_a_fresh_writer_removes_only_its_own_leftover_temporary_files(tmp_path: Path) -> None:
    directory = _data(tmp_path)
    _plant(directory / NAME, payload(5))
    _plant(directory / "keep.txt", b"not ours")
    _plant(directory / ".probe.json.123.4", b"n=")
    _plant(directory / ".alive.json.1.1", b"another record's temporary file")
    _plant(directory / ".probe.json.5.x", b"not a temporary name")
    writer = PrivateRecordWriter(directory, SPEC)
    assert names(directory) == [".alive.json.1.1", ".probe.json.5.x", "keep.txt", NAME]
    assert writer.read() == payload(5)
    writer.close()
    (directory / ".probe.json.9.9").mkdir()
    with pytest.raises(PrivateRecordError, match="temporary name is a directory"):
        PrivateRecordWriter(directory, SPEC)


@linux_only
def test_a_fresh_writer_spares_every_other_record_and_its_temporary_files(tmp_path: Path) -> None:
    _control_stale_removal_spares_other_records(private_record, _data(tmp_path))


@linux_only
def test_mutant_deriving_a_broader_temporary_pattern_turns_the_directory_control_red(
    tmp_path: Path, mutant: Callable[[str], ModuleType]
) -> None:
    module = mutant("temp_pattern_any_record")
    directory = _data(tmp_path)
    with pytest.raises(
        AssertionError, match=re.escape("the writer left ['alive.json', 'crashes.json']")
    ):
        _control_stale_removal_spares_other_records(module, directory)


# --- kill -9 at every writer call (Linux) -------------------------------------------------------

WRITES = 4
SEED = 20261112
EXTRA_POINTS = 16
MIN_ITERATIONS = 50
PHASES = ("pre", "post")
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
REAP_TIMEOUT_S = 30
REAL_SUBJECT = "-"
BOOT = "123e4567-e89b-12d3-a456-426614174000"

CHILD = r"""
import importlib.util
import os
import signal
import sys
from pathlib import Path

kind, source, directory = sys.argv[1], sys.argv[2], Path(sys.argv[3])
base, writes, target, phase = int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
boot = sys.argv[8]
if source == "-":
    from trader.sys.power import private_record
else:
    spec = importlib.util.spec_from_file_location("trader.sys.power.private_record", source)
    private_record = importlib.util.module_from_spec(spec)
    sys.modules["trader.sys.power.private_record"] = private_record
    spec.loader.exec_module(private_record)


def say(text):
    os.write(1, (text + "\n").encode("ascii"))


def park(text):
    say(text)
    while True:
        signal.pause()


class CountedOs:
    wrapped = frozenset({"open", "fchmod", "write", "fsync", "replace", "unlink"})

    def __init__(self):
        self.count = 0
        self.armed = False

    def __getattr__(self, name):
        real = getattr(os, name)
        if name not in self.wrapped or not self.armed:
            return real

        def call(*args, **kwargs):
            self.count += 1
            here = self.count == target
            if here and phase == "pre":
                park(f"AT {self.count} pre {name}")
            result = real(*args, **kwargs)
            if here and phase == "post":
                park(f"AT {self.count} post {name}")
            return result

        return call


counted = CountedOs()
private_record.os = counted
if kind == "raw":
    record_spec = private_record.RecordSpec(name="probe.json", max_bytes=64)
    writer = private_record.PrivateRecordWriter(directory, record_spec)

    def one(stamp):
        writer.write(b"n=%020d" % stamp)
else:
    from trader.sys.power import crash_log

    recorder = crash_log.CrashLogRecorder(directory)

    def one(stamp):
        recorder.record_start(
            boot_id=boot,
            start_utc_ns=stamp,
            start_mono_ns=stamp,
            alive_boot_id=None,
            alive_mono_ns=None,
        )

for index in range(writes):
    stamp = base + index
    counted.armed = True
    one(stamp)
    counted.armed = False
    say(f"ACK {stamp}")
park(f"DONE {counted.count}")
"""


@dataclass(frozen=True)
class Killed:
    """What the child reported before the parent killed its session."""

    acked: int | None
    stopped: str


Survivor = Callable[[Path], int | None]
"""Reads the record after a kill: its newest stamp, or None when absent; raises when torn."""


def kill_points(operations: int, seed: int) -> list[tuple[int, str]]:
    """Every (call, phase) once, one point past the last call, seeded repeats; seeded order."""
    rng = random.Random(seed)  # noqa: S311 - a fixed order for a test, not a secret
    points = [(call, phase) for call in range(1, operations + 1) for phase in PHASES]
    points.append((operations + 1, PHASES[0]))
    points += [(rng.randrange(1, operations + 1), rng.choice(PHASES)) for _ in range(EXTRA_POINTS)]
    rng.shuffle(points)
    return points


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    source_root = str(Path(private_record.__file__).resolve().parents[3])
    inherited = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(part for part in (source_root, inherited) if part)
    return environment


def _follow(descriptor: int) -> Killed:
    """Read the child's lines until it parks; a silent or ended child fails the test."""
    acked: int | None = None
    pending = b""
    with selectors.DefaultSelector() as selector:
        selector.register(descriptor, selectors.EVENT_READ)
        while True:
            assert selector.select(WAIT_S), "the writer child made no progress"
            chunk = os.read(descriptor, 4096)
            assert chunk, "the writer child ended before its kill point"
            pending += chunk
            while b"\n" in pending:
                line, _, pending = pending.partition(b"\n")
                text = line.decode("ascii")
                if not text.startswith("ACK "):
                    return Killed(acked, text)
                acked = int(text.removeprefix("ACK "))


def kill_once(
    directory: Path, scratch: Path, *, kind: str, source: str, base: int, target: int, phase: str
) -> Killed:
    """Run one writer child to its kill point and kill its whole session there."""
    command = [
        sys.executable, "-c", CHILD, kind, source, str(directory),
        str(base), str(WRITES), str(target), phase, BOOT,
    ]  # fmt: skip
    errors_path = scratch / "child.err"
    with errors_path.open("wb") as errors:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=errors,
            bufsize=0,
            cwd=scratch,
            env=_environment(),
            start_new_session=True,
        )
        stream = process.stdout
        assert stream is not None
        try:
            try:
                killed = _follow(stream.fileno())
            except AssertionError as error:
                errors.flush()
                detail = errors_path.read_bytes()[-4000:].decode("utf-8", "replace")
                raise AssertionError(f"{error}\n{detail}") from error
            os.killpg(process.pid, signal.SIGKILL)
            assert process.wait(timeout=REAP_TIMEOUT_S) == -signal.SIGKILL
        finally:
            if process.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=REAP_TIMEOUT_S)
            stream.close()
    return killed


def raw_survivor(directory: Path) -> int | None:
    stored = read_private_record(directory, SPEC, owner_uid=os.geteuid())
    if stored is None:
        return None
    assert RECORD.fullmatch(stored) is not None, f"torn record {stored!r}"
    return int(stored.removeprefix(b"n="))


def check(stamp: int | None, floor: int | None, killed: Killed, ceiling: int) -> int | None:
    """The stamp after a kill: present once written, never older than the last acknowledged."""
    least = killed.acked if killed.acked is not None else floor
    if stamp is None:
        assert least is None, f"the record is gone after {killed}"
        return None
    assert stamp <= ceiling, (stamp, killed)
    if least is not None:
        assert stamp >= least, (stamp, killed)
    return stamp


@dataclass(frozen=True)
class LoopReport:
    iterations: int
    leftovers: int
    stopped_at: frozenset[str]


def kill_loop(
    home: Path, *, kind: str, source: str, survivor: Survivor, temp: re.Pattern[str]
) -> LoopReport:
    """Kill a writer at every call of its writes; the reader holds after each kill."""
    directory = home / "data"
    directory.mkdir(mode=0o700)
    scratch = home / "scratch"
    scratch.mkdir()
    base = 1000
    complete = kill_once(
        directory, scratch, kind=kind, source=source, base=base, target=0, phase="pre"
    )
    assert complete.acked == base + WRITES - 1, complete
    assert complete.stopped.startswith("DONE "), complete
    operations = int(complete.stopped.removeprefix("DONE "))
    assert operations >= WRITES, complete
    assert operations % WRITES == 0, complete
    floor = check(survivor(directory), None, complete, base + WRITES - 1)
    assert floor == base + WRITES - 1
    leftovers = 0
    stopped_at: set[str] = set()
    points = kill_points(operations, SEED)
    for target, phase in points:
        base += 1000
        killed = kill_once(
            directory, scratch, kind=kind, source=source, base=base, target=target, phase=phase
        )
        floor = check(survivor(directory), floor, killed, base + WRITES - 1)
        leftovers += sum(temp.fullmatch(name) is not None for name in names(directory))
        stopped_at.add(killed.stopped.split()[-1] if killed.stopped.startswith("AT ") else "DONE")
    return LoopReport(len(points), leftovers, frozenset(stopped_at))


def test_the_kill_points_cover_every_call_twice_in_a_seeded_order() -> None:
    points = kill_points(24, SEED)
    assert len(points) == 24 * 2 + 1 + EXTRA_POINTS
    assert (25, "pre") in points
    assert len(points) >= MIN_ITERATIONS
    assert {(call, phase) for call in range(1, 25) for phase in PHASES} <= set(points)
    assert points == kill_points(24, SEED)
    assert points != sorted(points)
    assert points != kill_points(24, SEED + 1)
    compile(CHILD, "<writer child>", "exec")


def test_the_survivor_check_refuses_a_lost_or_older_record() -> None:
    assert check(1003, 1003, Killed(None, "AT 1 pre open"), 2003) == 1003
    assert check(2001, 1003, Killed(2001, "AT 9 pre open"), 2003) == 2001
    with pytest.raises(AssertionError, match="gone"):
        check(None, 1003, Killed(None, "AT 1 pre open"), 2003)
    with pytest.raises(AssertionError):
        check(1003, 1003, Killed(2001, "AT 9 pre open"), 2003)
    with pytest.raises(AssertionError):
        check(2004, 1003, Killed(None, "AT 1 pre open"), 2003)


@linux_only
def test_a_writer_killed_at_any_call_never_loses_an_acknowledged_record(tmp_path: Path) -> None:
    report = kill_loop(tmp_path, kind="raw", source=REAL_SUBJECT, survivor=raw_survivor, temp=TEMP)
    assert report.iterations >= MIN_ITERATIONS
    assert report.stopped_at >= {"open", "fchmod", "write", "fsync", "replace", "DONE"}
    assert report.leftovers > 0, "no kill left a temporary file: the leftover path was not run"
    directory = tmp_path / "data"
    PrivateRecordWriter(directory, SPEC).close()
    assert names(directory) == [NAME]
    assert raw_survivor(directory) is not None


@linux_only
def test_mutant_in_place_writer_turns_the_kill_loop_red(tmp_path: Path) -> None:
    mutants = tmp_path / "mutants"
    mutants.mkdir()
    source = write_mutant("writer_in_place", mutants)
    with pytest.raises(AssertionError, match="torn record"):
        kill_loop(tmp_path, kind="raw", source=str(source), survivor=raw_survivor, temp=TEMP)
