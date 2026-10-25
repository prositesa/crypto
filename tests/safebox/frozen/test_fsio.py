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
        patch.setattr(fsio.os, "open", observe)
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

    monkeypatch.setattr(fsio.os, "open", forbidden)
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

    monkeypatch.setattr(fsio.os, "open", forbidden)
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

    monkeypatch.setattr(fsio.os, "open", forbidden)
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(tmp_path, cap=cast("int", cap))


@pytest.mark.parametrize("folder", [Path("relative"), Path("/a/../b"), Path("/a\x00b")])
def test_bad_folders_refuse_before_io(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> int:
        pytest.fail("invalid folder reached filesystem")

    monkeypatch.setattr(fsio.os, "open", forbidden)
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(folder)


def test_non_linux_refuses_without_a_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fsio.sys, "platform", "win32")
    with pytest.raises(fsio.FsioRefusedError, match=r"^SF1_INVALID_CONFIG$"):
        _read(tmp_path)


def test_absent_native_flag_refuses_before_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr(fsio.os, "O_NOFOLLOW")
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
        patch.setattr(fsio.os, "read", growing)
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
        patch.setattr(fsio.os, "read", grow_at_eof)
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
        patch.setattr(fsio.os, "read", link_after_read)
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
        patch.setattr(fsio.os, "open", swap)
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
        patch.setattr(fsio.os, "open", fault_open)
        patch.setattr(fsio.os, "fstat", fault_stat)
        if step == "read":
            patch.setattr(fsio.os, "read", fault_read)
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
            patch.setattr(fsio.os, "open", observe_open)
            patch.setattr(fsio.os, "close", close_and_report_error)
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
        patch.setattr(fsio.os, "close", once)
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
        patch.setattr(fsio.os, "read", interrupted)
        with pytest.raises(KeyboardInterrupt):
            _read(tmp_path)
    assert _fds() == before
