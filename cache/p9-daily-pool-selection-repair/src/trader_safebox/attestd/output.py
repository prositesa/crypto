"""The sealed memfd that hands one call's drained stdout and stderr to the runner (P78-2 D3, R2).

Owner documents: .cache/si-design/PLAN.md 4.7 (SI6A) and the P78-2 runtime design (D3).
The reply bound (512 KiB) is far below the 4 MiB stdout cap, so the bytes attestd drained travel
in an anonymous ``memfd_create(MFD_ALLOW_SEALING)`` file: stdout first, then stderr, nothing
else. attestd writes it once, adds the WRITE, GROW, SHRINK and SEAL seals (the IMAGE helper seals
its exec context the same way), checks the seals and the size, and hands over a READ-ONLY reopen
of it. Nobody, attestd included, can change those bytes afterwards; the runner checks the size
and both sha256 values of ``CallOutput`` before it parses anything.

Linux only (memfd and file seals); elsewhere every call refuses.
"""

import fcntl
import hashlib
import os
import stat
from typing import Final

from trader_safebox.attestd.reply import STDOUT_CAP_BYTES
from trader_safebox.attestd.spawn_profile import STDERR_CAP_BYTES

_NAME: Final = "attestd-call-output"
_CHUNK: Final = 64 * 1024


class OutputError(ValueError):
    """The output handoff cannot be made or verified; never echoes output bytes."""


def _required_seals() -> int:
    try:
        return int(fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE)
    except AttributeError:
        raise OutputError("file seals are not available") from None


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(descriptor, view[:_CHUNK])
        if written <= 0:
            raise OutputError("short memfd write")
        view = view[written:]


def _check(descriptor: int, size: int) -> None:
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_size != size:
        raise OutputError("handoff file is not the sealed output")
    seals = fcntl.fcntl(descriptor, fcntl.F_GET_SEALS)
    required = _required_seals()
    if seals & required != required:
        raise OutputError("handoff file is not fully sealed")


def _same_file(first: int, second: int) -> None:
    left, right = os.fstat(first), os.fstat(second)
    if (left.st_dev, left.st_ino) != (right.st_dev, right.st_ino):
        raise OutputError("read-only reopen is another file")


def seal_output(stdout: bytes, stderr: bytes) -> int:
    """A read-only descriptor of a sealed memfd holding ``stdout`` then ``stderr``.

    The caps hold here too: more than 4 MiB of stdout or 256 KiB of stderr is refused, never
    truncated. The caller owns (and must close) the returned descriptor.
    """
    if type(stdout) is not bytes or type(stderr) is not bytes:
        raise OutputError("output must be bytes")
    if len(stdout) > STDOUT_CAP_BYTES or len(stderr) > STDERR_CAP_BYTES:
        raise OutputError("output exceeds its pinned cap")
    required = _required_seals()
    size = len(stdout) + len(stderr)
    try:
        writable = os.memfd_create(_NAME, os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    except (AttributeError, OSError):
        raise OutputError("memfd is not available") from None
    readable = -1
    try:
        _write_all(writable, stdout)
        _write_all(writable, stderr)
        fcntl.fcntl(writable, fcntl.F_ADD_SEALS, required)
        _check(writable, size)
        readable = os.open(f"/proc/self/fd/{writable}", os.O_RDONLY | os.O_CLOEXEC)
        _same_file(readable, writable)
        _check(readable, size)
    except (OSError, OutputError) as error:
        if readable >= 0:
            os.close(readable)
        if isinstance(error, OutputError):
            raise
        raise OutputError("sealed output handoff failed") from None
    finally:
        os.close(writable)
    return readable


def read_sealed(descriptor: int, stdout_bytes: int, stderr_bytes: int) -> tuple[bytes, bytes]:
    """Verify a handoff (sealed, read-only, exact size) and read both sections by offset."""
    if type(descriptor) is not int or descriptor < 0:
        raise OutputError("invalid handoff descriptor")
    for value, cap in ((stdout_bytes, STDOUT_CAP_BYTES), (stderr_bytes, STDERR_CAP_BYTES)):
        if type(value) is not int or not 0 <= value <= cap:
            raise OutputError("invalid handoff section size")
    try:
        _check(descriptor, stdout_bytes + stderr_bytes)
        if fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
            raise OutputError("handoff descriptor is writable")
        data = b""
        while len(data) < stdout_bytes + stderr_bytes:
            chunk = os.pread(descriptor, _CHUNK, len(data))
            if not chunk:
                raise OutputError("handoff file ended early")
            data += chunk
    except OSError:
        raise OutputError("handoff read failed") from None
    return data[:stdout_bytes], data[stdout_bytes:]


def digest(data: bytes) -> str:
    """The sha256 hex of exact bytes (the CallOutput section digests)."""
    return hashlib.sha256(data).hexdigest()
