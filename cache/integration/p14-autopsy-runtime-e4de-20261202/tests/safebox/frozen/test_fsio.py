# FROZEN: invariant
"""SF1 native verified READ oracles (si-design PLAN 4.1, SI5).

Only synthetic files in private pytest scratch are used. These controls do not
install a release, read credentials, provide production trust or accept SF1 WRITE.
"""

import hashlib
import os
import re
import select
import signal
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final, cast

import pytest

from trader_safebox import fsio

NAME: Final = "release.bundle"
PATTERN: Final = re.compile(r"release\.bundle")
DATA: Final = b"synthetic signed-artifact body"
CAP: Final = 128
CHILD_WAIT_SECONDS: Final = 5
FAULT_MARKER: Final = "PRIVATE_NATIVE_NAME_AND_BODY"


def _fds() -> set[int]:
    found: set[int] = set()
    for entry in Path("/proc/self/fd").iterdir():
        descriptor = int(entry.name)
        try:
            os.fstat(descriptor)
        except OSError:
            continue
        found.add(descriptor)
    return found


def _read(
    folder: Path,
    *,
    name: str = NAME,
    cap: int = CAP,
    verify: Callable[[bytes], bool] | None = None,
    events: list[str] | None = None,
    pattern: re.Pattern[str] = PATTERN,
) -> bytes | None:
    expected = hashlib.sha256(DATA).digest()
    sink = [] if events is None else events

    def digest_matches(data: bytes) -> bool:
        return hashlib.sha256(data).digest() == expected

    return fsio.read_verified(
        folder,
        name,
        name_pattern=pattern,
        max_bytes=cap,
        verify=digest_matches if verify is None else verify,
        security_event=sink.append,
    )


def _file(folder: Path, data: bytes = DATA) -> Path:
    path = folder / NAME
    path.write_bytes(data)
    return path


def _bounded_child(operation: Callable[[], None]) -> None:
    """A missing O_NONBLOCK on a real FIFO fails finitely instead of hanging pytest."""
    read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        try:
            operation()
        except BaseException:  # noqa: BLE001 - isolated child reports failure without traceback.
            os.write(write_fd, b"E")
            os._exit(1)
        os.write(write_fd, b"P")
        os._exit(0)
    os.close(write_fd)
    reaped = False
    try:
        assert select.select([read_fd], [], [], CHILD_WAIT_SECONDS)[0], "native reader blocked"
        assert os.read(read_fd, 1) == b"P"
        _, status = os.waitpid(pid, 0)
        reaped = True
        assert status == 0
    finally:
        if not reaped:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(read_fd)


def test_returns_the_one_actual_verified_immutable_copy_and_closes_fds(tmp_path: Path) -> None:
    path = _file(tmp_path)
    seen: list[bytes] = []
    events: list[str] = []
    expected = hashlib.sha256(DATA).digest()

    def verify(data: bytes) -> bool:
        assert type(data) is bytes
        assert hashlib.sha256(data).digest() == expected
        seen.append(data)
        path.unlink()
        path.write_bytes(b"replacement must never be reopened")
        return True

    before = _fds()
    result = _read(tmp_path, verify=verify, events=events)
    assert result == DATA
    assert len(seen) == 1
    assert result is seen[0]
    assert events == []
    assert path.read_bytes() != result
    assert _fds() == before


def test_descriptor_flags_and_each_directory_component_are_native(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "a" / "b"
    folder.mkdir(parents=True)
    _file(folder)
    original = os.open
    opened: list[tuple[str, int, int | None]] = []

    def observe(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        descriptor = original(path, flags, mode, dir_fd=dir_fd)
        assert not os.get_inheritable(descriptor)
        opened.append((str(path), flags, dir_fd))
        return descriptor

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", observe)
        assert _read(folder) == DATA
    assert opened[0][0] == "/"
    assert [path for path, _, _ in opened[1:-1]] == list(folder.parts[1:])
    directory_flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    assert all(flags & directory_flags == directory_flags for _, flags, _ in opened[:-1])
    assert all(owner is not None for _, _, owner in opened[1:])
    assert opened[-1][0] == NAME
    file_flags = os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    assert opened[-1][1] & file_flags == file_flags
    assert _fds() == before


@pytest.mark.parametrize(
    "name", ["", ".", "..", "../release.bundle", "x/y", "x\\y", "x\x00y", "other"]
)
def test_invalid_names_are_ignored_after_only_fixed_security_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    events: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid entry reached filesystem")

    monkeypatch.setattr(os, "open", forbidden)
    assert _read(tmp_path, name=name, events=events) is None
    assert events == ["SF1_INVALID_NAME"]


def test_a_broad_regex_cannot_admit_a_path_component_escape(tmp_path: Path) -> None:
    for name in (".", "..", "../release.bundle", "/release.bundle", "a/b", "a\\b", "x\x00y"):
        events: list[str] = []
        assert (
            _read(tmp_path, name=name, pattern=re.compile(r".*", re.DOTALL), events=events) is None
        )
        assert events == ["SF1_INVALID_NAME"]


def test_failed_security_sink_refuses_without_echo_or_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def sink(code: str) -> None:
        assert code == "SF1_INVALID_NAME"
        raise RuntimeError(FAULT_MARKER)

    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid name reached filesystem")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_EVENT_REFUSED$") as caught:
        fsio.read_verified(
            tmp_path,
            FAULT_MARKER,
            name_pattern=PATTERN,
            max_bytes=CAP,
            verify=lambda _data: True,
            security_event=sink,
        )
    assert caught.value.__suppress_context__
    assert FAULT_MARKER not in str(caught.value)


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, "128"])
def test_bad_caps_refuse_before_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cap: object
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid cap reached filesystem")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(tmp_path, cap=cast("int", cap))


@pytest.mark.parametrize("folder", [Path("relative"), Path("/a/../b"), Path("/a\x00b")])
def test_bad_folders_refuse_before_io(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid folder reached filesystem")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(folder)


def test_non_linux_refuses_without_a_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(tmp_path)


def test_absent_native_flag_refuses_before_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr(os, "O_NOFOLLOW")
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(tmp_path)


@pytest.mark.parametrize("answer", [False, None, 1, "yes"])
def test_only_exact_true_from_one_verifier_can_release_bytes(
    tmp_path: Path, answer: object
) -> None:
    _file(tmp_path)
    seen: list[bytes] = []

    def verify(data: bytes) -> bool:
        seen.append(data)
        return cast("bool", answer)

    before = _fds()
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_VERIFY_REFUSED$"):
        _read(tmp_path, verify=verify)
    assert seen == [DATA]
    assert _fds() == before


def test_verifier_exception_has_only_fixed_code_and_no_echo(tmp_path: Path) -> None:
    _file(tmp_path)

    def verify(data: bytes) -> bool:
        assert data == DATA
        raise RuntimeError(FAULT_MARKER)

    before = _fds()
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_VERIFY_REFUSED$") as caught:
        _read(tmp_path, verify=verify)
    assert caught.value.__suppress_context__
    assert FAULT_MARKER not in str(caught.value)
    assert _fds() == before


@pytest.mark.parametrize("size", [0, CAP - 1, CAP])
def test_actual_size_boundaries_are_checked_on_bytes(tmp_path: Path, size: int) -> None:
    data = b"x" * size
    _file(tmp_path, data)
    seen: list[bytes] = []

    def verify(actual: bytes) -> bool:
        seen.append(actual)
        return actual == data

    assert _read(tmp_path, verify=verify) == data
    assert seen == [data]


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "directory", "oversize", "missing"])
def test_real_bad_entries_refuse_before_verifier_and_do_not_leak(tmp_path: Path, kind: str) -> None:
    target = tmp_path / NAME
    if kind == "symlink":
        original = tmp_path / "untrusted-target"
        original.write_bytes(DATA)
        target.symlink_to(original)
    elif kind == "hardlink":
        original = tmp_path / "another-name"
        original.write_bytes(DATA)
        os.link(original, target)
    elif kind == "directory":
        target.mkdir()
    elif kind == "oversize":
        target.write_bytes(b"x" * (CAP + 1))
    seen: list[bytes] = []

    def verify(data: bytes) -> bool:
        seen.append(data)
        return True

    before = _fds()
    with pytest.raises(fsio.FsioRefusedError):
        _read(tmp_path, verify=verify)
    assert seen == []
    assert _fds() == before


def test_real_fifo_is_refused_without_waiting_for_a_writer(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / NAME, mode=0o600)
    assert stat.S_ISFIFO((tmp_path / NAME).lstat().st_mode)

    def operation() -> None:
        before = _fds()
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_FILE_REFUSED$"):
            _read(tmp_path)
        assert _fds() == before

    _bounded_child(operation)


@pytest.mark.parametrize("ancestor", [False, True])
def test_symlink_folder_or_any_intermediate_ancestor_refuses(
    tmp_path: Path, ancestor: bool
) -> None:
    actual = tmp_path / "actual"
    actual.mkdir()
    if ancestor:
        actual = actual / "nested"
        actual.mkdir()
    _file(actual)
    linked = tmp_path / "linked"
    linked.symlink_to(actual.parent if ancestor else actual, target_is_directory=True)
    folder = linked / "nested" if ancestor else linked
    before = _fds()
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_READ_REFUSED$"):
        _read(folder)
    assert _fds() == before


def test_growth_during_read_cannot_exceed_the_explicit_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _file(tmp_path, b"start")
    original = os.read
    reads = 0
    requested: list[int] = []

    def growing(descriptor: int, count: int) -> bytes:
        nonlocal reads
        requested.append(count)
        block = original(descriptor, count)
        reads += 1
        if reads == 1:
            with path.open("ab") as stream:
                stream.write(b"x" * (CAP + 1))
        return block

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "read", growing)
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_SIZE_REFUSED$"):
            _read(tmp_path)
    assert len(requested) == 2
    assert requested == [CAP + 1, CAP + 1 - len(b"start")]
    assert _fds() == before


def test_growth_at_eof_is_rechecked_before_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _file(tmp_path)
    original = os.read

    def grow_at_eof(descriptor: int, count: int) -> bytes:
        block = original(descriptor, count)
        if not block:
            path.write_bytes(b"x" * (CAP + 1))
        return block

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "read", grow_at_eof)
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_SIZE_REFUSED$"):
            _read(tmp_path)
    assert _fds() == before


def test_a_new_hardlink_after_open_is_rechecked_before_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _file(tmp_path)
    original = os.read
    linked = False

    def link_after_read(descriptor: int, count: int) -> bytes:
        nonlocal linked
        block = original(descriptor, count)
        if not linked:
            os.link(path, tmp_path / "added-hardlink")
            linked = True
        return block

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "read", link_after_read)
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_FILE_REFUSED$"):
            _read(tmp_path)
    assert _fds() == before


def test_replacing_directory_after_open_cannot_switch_the_copied_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "shared"
    folder.mkdir()
    _file(folder)
    original = os.open
    entry_opens = 0

    def swap(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal entry_opens
        descriptor = original(path, flags, mode, dir_fd=dir_fd)
        if str(path) == NAME:
            entry_opens += 1
            folder.rename(tmp_path / "old-shared")
            folder.mkdir()
            _file(folder, b"substituted artifact")
        return descriptor

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", swap)
        assert _read(folder) == DATA
    assert entry_opens == 1
    assert (folder / NAME).read_bytes() != DATA
    assert _fds() == before


@pytest.mark.parametrize("step", ["root", "ancestor", "entry", "stat1", "read", "stat2"])
def test_native_faults_close_all_owned_fds_and_do_not_echo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    _file(tmp_path)
    native_open, native_stat = os.open, os.fstat
    stat_calls = 0

    def fault_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if (
            (step == "root" and str(path) == "/")
            or (step == "ancestor" and str(path) == tmp_path.name)
            or (step == "entry" and str(path) == NAME)
        ):
            raise OSError(FAULT_MARKER)
        return native_open(path, flags, mode, dir_fd=dir_fd)

    def fault_stat(descriptor: int) -> os.stat_result:
        nonlocal stat_calls
        stat_calls += 1
        if (step == "stat1" and stat_calls == 1) or (step == "stat2" and stat_calls == 2):
            raise OSError(FAULT_MARKER)
        return native_stat(descriptor)

    def fault_read(_descriptor: int, _count: int) -> bytes:
        raise OSError(FAULT_MARKER)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", fault_open)
        patch.setattr(os, "fstat", fault_stat)
        if step == "read":
            patch.setattr(os, "read", fault_read)
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_READ_REFUSED$") as caught:
            _read(tmp_path)
        assert FAULT_MARKER not in str(caught.value)
        assert caught.value.__suppress_context__
    assert _fds() == before


def _leaf_messages(error: BaseException) -> list[str]:
    if isinstance(error, BaseExceptionGroup):
        return [message for child in error.exceptions for message in _leaf_messages(child)]
    return [str(error)]


@pytest.mark.parametrize("primary_failure", [False, True])
def test_close_failure_never_retries_fd_and_preserves_primary_truth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, primary_failure: bool
) -> None:
    _file(tmp_path)
    native_open, native_close = os.open, os.close
    entry = -1
    reused = -1
    failed = False

    def observe_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal entry
        descriptor = native_open(path, flags, mode, dir_fd=dir_fd)
        if str(path) == NAME:
            entry = descriptor
        return descriptor

    def close_and_report_error(descriptor: int) -> None:
        nonlocal failed, reused
        native_close(descriptor)
        if descriptor == entry and not failed:
            failed = True
            # Actual descriptor reuse: a retry could close this unrelated object.
            reused = native_open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            assert reused == descriptor
            raise InterruptedError(FAULT_MARKER)

    before = _fds()
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", observe_open)
            patch.setattr(os, "close", close_and_report_error)
            with pytest.raises(BaseExceptionGroup) as caught:
                _read(tmp_path, verify=lambda _data: not primary_failure)
        assert failed
        assert reused == entry
        os.fstat(reused)
        messages = _leaf_messages(caught.value)
        assert messages == (
            ["SF1_VERIFY_REFUSED", "SF1_CLOSE_REFUSED"]
            if primary_failure
            else ["SF1_CLOSE_REFUSED"]
        )
        assert FAULT_MARKER not in str(caught.value)
    finally:
        if reused >= 0:
            native_close(reused)
    assert _fds() == before


def test_ancestor_close_failure_still_closes_the_new_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _file(tmp_path)
    original = os.close
    failed = False

    def once(descriptor: int) -> None:
        nonlocal failed
        original(descriptor)
        if not failed:
            failed = True
            raise OSError(FAULT_MARKER)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "close", once)
        with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_CLOSE_REFUSED$") as caught:
            _read(tmp_path)
        assert FAULT_MARKER not in str(caught.value)
    assert failed
    assert _fds() == before


def test_keyboard_interrupt_during_read_still_closes_owned_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _file(tmp_path)

    def interrupted(_descriptor: int, _count: int) -> bytes:
        raise KeyboardInterrupt

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "read", interrupted)
        with pytest.raises(KeyboardInterrupt):
            _read(tmp_path)
    assert _fds() == before


TEMP_NAME: Final = "release.tmp_1"
TEMP_PATTERN: Final = re.compile(r"release\.tmp_[0-9]+")


def _write(
    folder: Path,
    data: bytes = DATA,
    *,
    temp_name: str = TEMP_NAME,
    mode: int = 0o600,
    events: list[str] | None = None,
) -> fsio.WriteOutcome | None:
    sink = [] if events is None else events
    return fsio.write_atomic(
        folder,
        NAME,
        data,
        policy=fsio.WritePolicy(PATTERN, TEMP_PATTERN, CAP, mode),
        temp_name=temp_name,
        security_event=sink.append,
    )


def _outcome(
    error: fsio.FsioWriteError, published: bool | None, synced: bool, retained: bool
) -> None:
    assert error.outcome.published is published
    assert error.outcome.directory_synced is synced
    assert error.outcome.temporary_may_remain is retained
    assert FAULT_MARKER not in str(error)
    assert error.__suppress_context__


@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_write_real_bytes_atomic_replace_and_explicit_folder_mode(
    tmp_path: Path, mode: int
) -> None:
    target = _file(tmp_path, b"old artifact")
    events: list[str] = []
    before = _fds()
    outcome = _write(tmp_path, mode=mode, events=events)
    assert outcome == fsio.WriteOutcome(
        published=True, directory_synced=True, temporary_may_remain=False
    )
    assert target.read_bytes() == DATA
    assert stat.S_IMODE(target.stat().st_mode) == mode
    assert target.stat().st_nlink == 1
    assert not (tmp_path / TEMP_NAME).exists()
    assert events == []
    assert _fds() == before


def test_write_real_final_symlink_is_replaced_without_following_target(tmp_path: Path) -> None:
    other = tmp_path / "must-not-change"
    other.write_bytes(b"untouched target")
    destination = tmp_path / NAME
    destination.symlink_to(other)
    assert _write(tmp_path) == fsio.WriteOutcome(
        published=True, directory_synced=True, temporary_may_remain=False
    )
    assert not destination.is_symlink()
    assert destination.read_bytes() == DATA
    assert other.read_bytes() == b"untouched target"


@pytest.mark.parametrize("kind", ["file", "symlink", "fifo"])
def test_write_temp_collision_refuses_once_and_preserves_every_existing_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    destination = _file(tmp_path, b"old")
    temporary = tmp_path / TEMP_NAME
    other = tmp_path / "other"
    other.write_bytes(b"unrelated")
    if kind == "file":
        temporary.write_bytes(b"existing temp")
    elif kind == "symlink":
        temporary.symlink_to(other)
    else:
        os.mkfifo(temporary, mode=0o600)
    identity = temporary.lstat()
    native = os.open
    attempts = 0

    def observe(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal attempts
        if str(path) == TEMP_NAME:
            attempts += 1
        return native(path, flags, mode, dir_fd=dir_fd)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", observe)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_TEMP_COLLISION$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=False, synced=False, retained=False)
    assert attempts == 1
    assert temporary.lstat().st_ino == identity.st_ino
    assert destination.read_bytes() == b"old"
    assert other.read_bytes() == b"unrelated"
    assert _fds() == before


@pytest.mark.parametrize("mode", [True, 0o400, 0o666, 0o777, 0o1600, 0o2600, 0o4600])
def test_write_rejects_undocumented_or_special_modes_before_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: int
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid write policy reached native open")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(fsio.FsioWriteError, match=r"^SF1_INVALID_CONFIG$") as caught:
        _write(tmp_path, mode=mode)
    _outcome(caught.value, published=False, synced=False, retained=False)


@pytest.mark.parametrize("data", [b"x" * (CAP + 1), bytearray(b"x"), "not bytes", None])
def test_write_bounded_native_bytes_before_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, data: object
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("bad data reached native open")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(fsio.FsioWriteError) as caught:
        _write(tmp_path, cast("bytes", data))
    assert str(caught.value) == (
        "SF1_SIZE_REFUSED" if type(data) is bytes else "SF1_INVALID_CONFIG"
    )
    _outcome(caught.value, published=False, synced=False, retained=False)


def test_write_invalid_flat_names_emit_only_fixed_event_before_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid write name reached native open")

    monkeypatch.setattr(os, "open", forbidden)
    for name, temporary in (("../release.bundle", TEMP_NAME), (NAME, "../release.tmp_1")):
        events: list[str] = []
        outcome = fsio.write_atomic(
            tmp_path,
            name,
            DATA,
            policy=fsio.WritePolicy(PATTERN, TEMP_PATTERN, CAP, 0o600),
            temp_name=temporary,
            security_event=events.append,
        )
        assert outcome is None
        assert events == ["SF1_INVALID_NAME"]


def test_write_event_sink_failure_has_datafree_error_and_no_publication(tmp_path: Path) -> None:
    def sink(_code: str) -> None:
        raise RuntimeError(FAULT_MARKER)

    with pytest.raises(fsio.FsioWriteError, match=r"^SF1_EVENT_REFUSED$") as caught:
        fsio.write_atomic(
            tmp_path,
            "../invalid",
            DATA,
            policy=fsio.WritePolicy(PATTERN, TEMP_PATTERN, CAP, 0o600),
            temp_name=TEMP_NAME,
            security_event=sink,
        )
    _outcome(caught.value, published=False, synced=False, retained=False)
    assert list(tmp_path.iterdir()) == []


def test_write_same_temporary_and_final_name_cannot_publish_early(tmp_path: Path) -> None:
    policy = fsio.WritePolicy(PATTERN, PATTERN, CAP, 0o600)
    with pytest.raises(fsio.FsioWriteError, match=r"^SF1_INVALID_CONFIG$") as caught:
        fsio.write_atomic(
            tmp_path, NAME, DATA, policy=policy, temp_name=NAME, security_event=lambda _code: None
        )
    _outcome(caught.value, published=False, synced=False, retained=False)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("size", [0, CAP])
def test_write_exact_bytes_size_boundaries(tmp_path: Path, size: int) -> None:
    data = b"x" * size
    assert _write(tmp_path, data) == fsio.WriteOutcome(
        published=True, directory_synced=True, temporary_may_remain=False
    )
    assert (tmp_path / NAME).read_bytes() == data


def test_write_short_writes_and_one_interruption_finish_one_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native = os.write
    calls = 0
    written: list[bytes] = []

    def short(descriptor: int, data: bytes | memoryview[int]) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise InterruptedError(FAULT_MARKER)
        part = bytes(data[:3])
        count = native(descriptor, part)
        written.append(part[:count])
        return count

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "write", short)
        assert _write(tmp_path) == fsio.WriteOutcome(
            published=True, directory_synced=True, temporary_may_remain=False
        )
    assert b"".join(written) == DATA
    assert calls > 2
    assert (tmp_path / NAME).read_bytes() == DATA
    assert _fds() == before


def test_write_native_flags_temp_mode_and_fsync_rename_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = _file(tmp_path, b"old")
    native_open, native_sync, native_replace = os.open, os.fsync, os.replace
    stages: list[str] = []
    temp_fd = -1
    folder_fd = -1

    def observe_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal temp_fd, folder_fd
        descriptor = native_open(path, flags, mode, dir_fd=dir_fd)
        if str(path) == TEMP_NAME:
            required = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            assert flags == required
            assert mode == 0o600
            assert not os.get_inheritable(descriptor)
            temp_fd = descriptor
            assert dir_fd is not None
            folder_fd = dir_fd
        return descriptor

    def sync(descriptor: int) -> None:
        if descriptor == temp_fd:
            assert destination.read_bytes() == b"old"
            assert (tmp_path / TEMP_NAME).read_bytes() == DATA
            assert stat.S_IMODE(os.fstat(temp_fd).st_mode) == 0o640
            stages.append("temp_fsync")
        else:
            assert descriptor == folder_fd
            assert destination.read_bytes() == DATA
            stages.append("directory_fsync")
        native_sync(descriptor)

    def replace(
        source: str | os.PathLike[str],
        target: str | os.PathLike[str],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        assert str(source) == TEMP_NAME
        assert str(target) == NAME
        assert src_dir_fd == dst_dir_fd == folder_fd
        assert stages == ["temp_fsync"]
        assert destination.read_bytes() == b"old"
        stages.append("same_directory_rename")
        native_replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "open", observe_open)
        patch.setattr(os, "fsync", sync)
        patch.setattr(os, "replace", replace)
        assert _write(tmp_path, mode=0o640) == fsio.WriteOutcome(
            published=True, directory_synced=True, temporary_may_remain=False
        )
    assert stages == ["temp_fsync", "same_directory_rename", "directory_fsync"]
    assert _fds() == before


@pytest.mark.parametrize("stage", ["write", "temp_fsync", "rename", "directory_fsync"])
def test_write_faults_preserve_publication_truth_without_false_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    destination = _file(tmp_path, b"old")
    native_write, native_sync = os.write, os.fsync
    calls = 0

    def writing(descriptor: int, data: bytes | memoryview[int]) -> int:
        nonlocal calls
        if stage == "write":
            calls += 1
            if calls == 1:
                return native_write(descriptor, data[:3])
            raise OSError(FAULT_MARKER)
        return native_write(descriptor, data)

    def syncing(descriptor: int) -> None:
        is_directory = stat.S_ISDIR(os.fstat(descriptor).st_mode)
        if (stage == "temp_fsync" and not is_directory) or (
            stage == "directory_fsync" and is_directory
        ):
            raise OSError(FAULT_MARKER)
        native_sync(descriptor)

    def rename_failure(
        _source: str | os.PathLike[str],
        _target: str | os.PathLike[str],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        assert src_dir_fd == dst_dir_fd
        raise OSError(FAULT_MARKER)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "write", writing)
        patch.setattr(os, "fsync", syncing)
        if stage == "rename":
            patch.setattr(os, "replace", rename_failure)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_WRITE_REFUSED$") as caught:
            _write(tmp_path)
    published = True if stage == "directory_fsync" else None if stage == "rename" else False
    retained = stage != "directory_fsync"
    _outcome(caught.value, published=published, synced=False, retained=retained)
    assert destination.read_bytes() == (DATA if published is True else b"old")
    if stage == "write":
        assert (tmp_path / TEMP_NAME).read_bytes() == DATA[:3]
    assert (tmp_path / TEMP_NAME).exists() is retained
    assert _fds() == before


@pytest.mark.parametrize("count", [0, -1, CAP + 1])
def test_write_impossible_short_write_counts_refuse_without_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int
) -> None:
    def broken(_descriptor: int, _data: bytes | memoryview[int]) -> int:
        return count

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "write", broken)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_WRITE_REFUSED$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=False, synced=False, retained=True)
    assert not (tmp_path / NAME).exists()
    assert _fds() == before


def test_write_does_not_unlink_an_attacker_replacement_during_failure_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = _file(tmp_path, b"old")
    native_sync, native_unlink = os.fsync, os.unlink
    changed = False

    def replace_temp_then_fail(descriptor: int) -> None:
        nonlocal changed
        native_sync(descriptor)
        if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
            native_unlink(tmp_path / TEMP_NAME)
            (tmp_path / TEMP_NAME).write_bytes(b"attacker replacement")
            changed = True
            raise OSError(FAULT_MARKER)

    def forbidden_unlink(*_args: object, **_kwargs: object) -> None:
        pytest.fail("shared-folder failure cleanup must not unlink a raced name")

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", replace_temp_then_fail)
        patch.setattr(os, "unlink", forbidden_unlink)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_WRITE_REFUSED$") as caught:
            _write(tmp_path)
    assert changed
    _outcome(caught.value, published=False, synced=False, retained=True)
    assert (tmp_path / TEMP_NAME).read_bytes() == b"attacker replacement"
    assert destination.read_bytes() == b"old"
    assert _fds() == before


def test_write_detects_source_identity_swap_before_rename_without_deleting_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _file(tmp_path, b"old")
    native = os.fsync

    def swap(descriptor: int) -> None:
        native(descriptor)
        (tmp_path / TEMP_NAME).unlink()
        (tmp_path / TEMP_NAME).write_bytes(b"other file")

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", swap)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_TEMP_REPLACED$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=False, synced=False, retained=True)
    assert (tmp_path / TEMP_NAME).read_bytes() == b"other file"
    assert (tmp_path / NAME).read_bytes() == b"old"
    assert _fds() == before


def test_write_observed_postrename_swap_is_published_refusal_without_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native = os.replace

    def raced(
        source: str | os.PathLike[str],
        target: str | os.PathLike[str],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        native(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        (tmp_path / NAME).unlink()
        (tmp_path / NAME).write_bytes(b"later replacement")

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", raced)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_PUBLICATION_CHANGED$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=True, synced=False, retained=False)
    assert (tmp_path / NAME).read_bytes() == b"later replacement"
    assert not (tmp_path / TEMP_NAME).exists()
    assert _fds() == before


def test_write_rename_succeeded_but_unconfirmed_is_unknown_not_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native = os.replace

    def interrupted(
        source: str | os.PathLike[str],
        target: str | os.PathLike[str],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        native(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        raise InterruptedError(FAULT_MARKER)

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_WRITE_REFUSED$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=None, synced=False, retained=True)
    assert (tmp_path / NAME).read_bytes() == DATA
    assert not (tmp_path / TEMP_NAME).exists()
    assert _fds() == before


@pytest.mark.parametrize("directory_sync_fails", [False, True])
def test_write_close_failure_does_not_close_reused_fd_or_erase_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, directory_sync_fails: bool
) -> None:
    native_open, native_close, native_sync = os.open, os.close, os.fsync
    entry = -1
    reused = -1
    failed = False

    def opening(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal entry
        descriptor = native_open(path, flags, mode, dir_fd=dir_fd)
        if str(path) == TEMP_NAME:
            entry = descriptor
        return descriptor

    def syncing(descriptor: int) -> None:
        if directory_sync_fails and stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(FAULT_MARKER)
        native_sync(descriptor)

    def closing(descriptor: int) -> None:
        nonlocal reused, failed
        native_close(descriptor)
        if descriptor == entry and not failed:
            failed = True
            reused = native_open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            assert reused == entry
            raise InterruptedError(FAULT_MARKER)

    before = _fds()
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "open", opening)
            patch.setattr(os, "fsync", syncing)
            patch.setattr(os, "close", closing)
            with pytest.raises(ExceptionGroup) as caught:
                _write(tmp_path)
        assert failed
        os.fstat(reused)
        errors = caught.value.exceptions
        assert len(errors) == (2 if directory_sync_fails else 1)
        for error in errors:
            assert isinstance(error, fsio.FsioWriteError)
            assert error.outcome == fsio.WriteOutcome(
                published=True,
                directory_synced=not directory_sync_fails,
                temporary_may_remain=False,
            )
        assert _leaf_messages(caught.value) == (
            ["SF1_WRITE_REFUSED", "SF1_CLOSE_REFUSED"]
            if directory_sync_fails
            else ["SF1_CLOSE_REFUSED"]
        )
        assert (tmp_path / NAME).read_bytes() == DATA
    finally:
        if reused >= 0:
            native_close(reused)
    assert _fds() == before


def test_write_rejects_intermediate_symlink_ancestor(tmp_path: Path) -> None:
    actual = tmp_path / "actual"
    actual.mkdir()
    folder = actual / "nested"
    folder.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(actual, target_is_directory=True)
    before = _fds()
    with pytest.raises(fsio.FsioWriteError, match=r"^SF1_WRITE_REFUSED$") as caught:
        _write(alias / "nested")
    _outcome(caught.value, published=False, synced=False, retained=False)
    assert list(folder.iterdir()) == []
    assert _fds() == before


def test_write_hardlink_noop_retains_temporary_truth_without_unlink_or_fd_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    native_replace = os.replace
    renames = 0
    observed_links: list[int] = []

    def hardlink_then_rename(
        source: str | os.PathLike[str],
        target: str | os.PathLike[str],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
    ) -> None:
        nonlocal renames
        assert src_dir_fd is not None
        assert src_dir_fd == dst_dir_fd
        os.link(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        native_replace(source, target, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)
        renames += 1
        observed_links.extend(
            os.stat(name, dir_fd=src_dir_fd, follow_symlinks=False).st_nlink
            for name in (source, target)
        )

    def forbidden_unlink(*_args: object, **_kwargs: object) -> None:
        pytest.fail("hardlink no-op refusal must not unlink either shared name")

    before = _fds()
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", hardlink_then_rename)
        patch.setattr(os, "unlink", forbidden_unlink)
        with pytest.raises(fsio.FsioWriteError, match=r"^SF1_PUBLICATION_CHANGED$") as caught:
            _write(tmp_path)
    _outcome(caught.value, published=True, synced=False, retained=True)
    assert renames == 1
    assert observed_links == [2, 2]
    temporary, destination = tmp_path / TEMP_NAME, tmp_path / NAME
    temp_details, final_details = temporary.stat(), destination.stat()
    assert temp_details.st_nlink == final_details.st_nlink == 2
    assert (temp_details.st_dev, temp_details.st_ino) == (
        final_details.st_dev,
        final_details.st_ino,
    )
    assert temporary.read_bytes() == destination.read_bytes() == DATA
    assert _fds() == before
