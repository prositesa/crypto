"""P78-2 R2/D3: the sealed memfd handoff of drained output (real Linux memfd and seals)."""

import errno
import fcntl
import hashlib
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from trader_safebox.attestd.output import OutputError, digest, read_sealed, seal_output
from trader_safebox.attestd.reply import STDOUT_CAP_BYTES
from trader_safebox.attestd.spawn_profile import STDERR_CAP_BYTES

ALL_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE


@contextmanager
def sealed(stdout: bytes, stderr: bytes) -> Iterator[int]:
    descriptor = seal_output(stdout, stderr)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def test_both_sections_round_trip_and_their_digests_match() -> None:
    stdout, stderr = b'{"type":"result"}\n' * 3, "خطأ\n".encode()
    with sealed(stdout, stderr) as descriptor:
        assert read_sealed(descriptor, len(stdout), len(stderr)) == (stdout, stderr)
        assert os.fstat(descriptor).st_size == len(stdout) + len(stderr)
    assert digest(stdout) == hashlib.sha256(stdout).hexdigest()


def test_the_handoff_is_fully_sealed_read_only_and_close_on_exec() -> None:
    with sealed(b"answer", b"err") as descriptor:
        assert fcntl.fcntl(descriptor, fcntl.F_GET_SEALS) & ALL_SEALS == ALL_SEALS
        assert fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        assert fcntl.fcntl(descriptor, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.write(descriptor, b"x")
        for size in (0, 3, 1024):
            with pytest.raises(OSError, match=r"Invalid argument|Bad file|not permitted"):
                os.ftruncate(descriptor, size)
        with pytest.raises(OSError, match="not permitted") as caught:
            fcntl.fcntl(descriptor, fcntl.F_ADD_SEALS, 0)
        assert caught.value.errno == errno.EPERM
        assert read_sealed(descriptor, 6, 3) == (b"answer", b"err")


def test_even_a_writable_reopen_cannot_write_grow_or_shrink_the_sealed_bytes() -> None:
    with sealed(b"abc", b"") as descriptor:
        writable = os.open(f"/proc/self/fd/{descriptor}", os.O_RDWR)
        try:
            with pytest.raises(PermissionError):
                os.write(writable, b"x")
            with pytest.raises(PermissionError):
                os.pwrite(writable, b"x", 1)
            with pytest.raises(PermissionError):
                os.ftruncate(writable, 1)
            with pytest.raises(PermissionError):
                os.ftruncate(writable, 1 << 20)
            with pytest.raises(PermissionError):
                fcntl.fcntl(writable, fcntl.F_ADD_SEALS, 0)
        finally:
            os.close(writable)
        assert read_sealed(descriptor, 3, 0) == (b"abc", b"")


@pytest.mark.parametrize(
    ("stdout", "stderr"),
    [(b"x" * (STDOUT_CAP_BYTES + 1), b""), (b"", b"e" * (STDERR_CAP_BYTES + 1))],
    ids=["stdout-over-4MiB", "stderr-over-256KiB"],
)
def test_the_caps_hold_through_the_handoff_and_are_never_truncated(
    stdout: bytes, stderr: bytes
) -> None:
    with pytest.raises(OutputError, match="cap"):
        seal_output(stdout, stderr)


def test_exactly_the_caps_are_handed_over_whole() -> None:
    stdout, stderr = b"o" * STDOUT_CAP_BYTES, b"e" * STDERR_CAP_BYTES
    with sealed(stdout, stderr) as descriptor:
        found = read_sealed(descriptor, len(stdout), len(stderr))
    assert (digest(found[0]), digest(found[1])) == (digest(stdout), digest(stderr))


@pytest.mark.parametrize("value", [("x", b""), (b"", bytearray(b"y")), (None, b"")])
def test_only_bytes_are_sealed(value: tuple[object, object]) -> None:
    with pytest.raises(OutputError):
        seal_output(*value)  # type: ignore[arg-type]


def test_read_sealed_refuses_a_size_mismatch_and_bad_section_sizes() -> None:
    with sealed(b"abc", b"de") as descriptor:
        for sizes in ((3, 1), (2, 2), (4, 2), (-1, 6), (True, 4), (STDOUT_CAP_BYTES + 1, 0)):
            with pytest.raises(OutputError):
                read_sealed(descriptor, *sizes)
        # A split with the right total reads other sections; the two CallOutput digests are what
        # bind the split, so the runner's sha256 check refuses it.
        moved = read_sealed(descriptor, 4, 1)
        assert moved == (b"abcd", b"e")
        assert (digest(moved[0]), digest(moved[1])) != (digest(b"abc"), digest(b"de"))


def test_read_sealed_refuses_unsealed_writable_or_other_files() -> None:
    plain = os.memfd_create("plain", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.write(plain, b"abc")
        with pytest.raises(OutputError, match="sealed"):
            read_sealed(plain, 3, 0)
        fcntl.fcntl(plain, fcntl.F_ADD_SEALS, ALL_SEALS)
        with pytest.raises(OutputError, match="writable"):
            read_sealed(plain, 3, 0)
    finally:
        os.close(plain)
    read_end, write_end = os.pipe()
    try:
        with pytest.raises(OutputError):
            read_sealed(read_end, 0, 0)
    finally:
        os.close(read_end)
        os.close(write_end)
    with tempfile.TemporaryFile() as handle:
        handle.write(b"abc")
        handle.flush()
        with pytest.raises(OutputError):
            read_sealed(handle.fileno(), 3, 0)
    with pytest.raises(OutputError):
        read_sealed(-1, 0, 0)


def test_sealing_leaves_no_descriptor_behind() -> None:
    before = len(list(Path("/proc/self/fd").iterdir()))
    for _ in range(20):
        with sealed(b"a", b"b"):
            pass
    with pytest.raises(OutputError):
        seal_output(b"x" * (STDOUT_CAP_BYTES + 1), b"")
    assert len(list(Path("/proc/self/fd").iterdir())) == before
