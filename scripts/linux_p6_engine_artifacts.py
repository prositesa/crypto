"""Verify the two fixed public ARM64 engine inputs; this is not a runner.

The existing protected lifecycle must open and own each descriptor, supply its
original deadline and close it. This module grants no execution or image authority.
"""

from __future__ import annotations

import hashlib
import os
import stat
import tarfile
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from types import ModuleType
    from typing import IO, BinaryIO

ENGINE_RELEASE: Final = "https://download.docker.com/linux/static/stable/aarch64/"
BUILDX_RELEASE: Final = "https://github.com/docker/buildx/releases/tag/v0.39.1"
LICENSE: Final = "Apache-2.0"

# Exact public release files, not a new generic size ceiling for other artifacts.
_PINS: Final = {
    "engine": (
        70_732_729,
        "a38c8a9ef6d17bce07499bfd3a3688542274769dc3b4f75c06ea2705fe65053e",
    ),
    "buildx": (
        63_570_080,
        "05c88e0f9152825e609a1cdb391faf14d5f94d23d071eaecb87bae69d98da8b8",
    ),
}
_CHUNK: Final = 65_536  # The existing protected source reader's chunk size.
_ENGINE_MEMBERS: Final = {
    "ctr": (21_954_720, "a6369ddbce84e1726cf8f4730ca2aed74c9c895c03a4f5b997516b9079d295e9"),
    "runc": (14_061_168, "a10943ce47bc222424a675b90a215ca9fbba240c1043b4bbbf230ad6ba52f3de"),
    "containerd-shim-runc-v2": (
        8_061_088,
        "54c4d739071199334f373324f578bb63b89810f567cb138802181e40c91a2f71",
    ),
    "docker-proxy": (2_753_842, "034998e1f85079f75ef620d133899631146cf6839bac0127e06fc55fee9fbe9f"),
    "docker-init": (664_624, "ec361e88a6b6c5fb2a8766e67d4c9e0e3639e044b679d221c1ddfe2f6e65d1cd"),
    "containerd": (36_569_248, "41b08cf35ac6eb46a990fc0d07ee5c959744a62cc8c4721da9c01fb9318eb51d"),
    "dockerd": (95_063_240, "0b6d78f6bb3779602834e8d0e79f7beaef60e7474a81345531758d73358645ee"),
    "docker": (32_462_211, "18ef622cfd90a2790d6eb391e5ec191fe02c80035902b8d14ef1a8e87a9eee7c"),
}


class ArtifactError(ValueError):
    """The fixed public input was not the approved exact file."""


def verify_input(control: ModuleType, descriptor: int, timer: int, kind: str) -> None:
    """Read the existing owned descriptor without changing its file offset."""
    row = _PINS.get(kind) if type(kind) is str else None
    if row is None:
        raise ArtifactError("public engine input kind refused")
    size, expected = row
    before = os.fstat(descriptor)
    identity = control._OwnedPrefix.identity_of(before)  # noqa: SLF001 -- Same Root owner identity.
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size != size:
        raise ArtifactError("public engine input metadata refused")
    digest = hashlib.sha256()
    offset = 0
    while offset < size:
        control._role_active(timer)  # noqa: SLF001 -- Original immutable job deadline.
        data = os.pread(descriptor, min(_CHUNK, size - offset), offset)
        if not data:
            raise ArtifactError("public engine input truncated")
        digest.update(data)
        offset += len(data)
    control._role_active(timer)  # noqa: SLF001 -- Original immutable job deadline.
    if (
        control._OwnedPrefix.identity_of(os.fstat(descriptor)) != identity  # noqa: SLF001
        or digest.hexdigest() != expected
    ):
        raise ArtifactError("public engine input identity refused")


class _PreadStream:
    """Bounded sequential view of the caller-owned input descriptor."""

    def __init__(self, control: ModuleType, descriptor: int, timer: int) -> None:
        self.control = control
        self.descriptor = descriptor
        self.timer = timer
        self.offset = 0

    def read(self, size: int) -> bytes:
        self.control._role_active(self.timer)  # noqa: SLF001 -- Original job deadline.
        data = os.pread(self.descriptor, size, self.offset)
        self.offset += len(data)
        return data


def _write_executable(
    control: ModuleType,
    timer: int,
    directory: int,
    name: str,
    stream: IO[bytes],
    size: int,
    pin: str,
) -> None:
    """Create a fixed-name executable once; the containing scope owns failure cleanup."""
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o500,
        dir_fd=directory,
    )
    try:
        digest = hashlib.sha256()
        count = 0
        while count < size:
            control._role_active(timer)  # noqa: SLF001 -- Original job deadline.
            data = stream.read(min(_CHUNK, size - count))
            if not data:
                raise ArtifactError("public engine executable truncated")  # noqa: TRY301
            digest.update(data)
            count += len(data)
            remaining = memoryview(data)
            while remaining:
                control._role_active(timer)  # noqa: SLF001 -- Original job deadline.
                written = os.write(fd, remaining)
                if written <= 0:
                    raise ArtifactError("public engine executable write failed")  # noqa: TRY301
                remaining = remaining[written:]
        if digest.hexdigest() != pin:
            raise ArtifactError("public engine executable digest refused")  # noqa: TRY301
        os.fchmod(fd, 0o500)
        os.fsync(fd)
    except BaseException as primary:
        try:
            os.close(fd)
        except BaseException as cleanup:  # noqa: BLE001 -- Preserve cancellation and cleanup.
            raise BaseExceptionGroup(
                "public engine executable cleanup", [primary, cleanup]
            ) from None
        raise
    else:
        os.close(fd)


def unpack_engine(control: ModuleType, descriptor: int, timer: int, directory: int) -> None:
    """Verify and stream only the pinned release's fixed members to an owned empty dir."""
    verify_input(control, descriptor, timer, "engine")
    before = control._OwnedPrefix.identity_of(os.fstat(descriptor))  # noqa: SLF001
    if os.listdir(directory):
        raise ArtifactError("public engine destination is not empty")
    seen: set[str] = set()
    seen_root = False
    try:
        with tarfile.open(
            fileobj=cast("BinaryIO", _PreadStream(control, descriptor, timer)), mode="r|gz"
        ) as archive:
            for member in archive:
                if member.name == "docker" and member.isdir() and not member.linkname:
                    if seen_root or seen:
                        raise ArtifactError("public engine directory duplicated")
                    seen_root = True
                    continue
                name = member.name.removeprefix("docker/")
                if (
                    member.name != f"docker/{name}"
                    or name not in _ENGINE_MEMBERS
                    or name in seen
                    or not member.isfile()
                    or member.linkname
                    or member.issparse()
                ):
                    raise ArtifactError("public engine member refused")
                size, pin = _ENGINE_MEMBERS[name]
                stream = archive.extractfile(member)
                if member.size != size or stream is None:
                    raise ArtifactError("public engine member size refused")
                _write_executable(control, timer, directory, name, stream, size, pin)
                seen.add(name)
    except (OSError, EOFError, tarfile.TarError) as error:
        raise ArtifactError("public engine archive unreadable") from error
    if (
        not seen_root
        or seen != set(_ENGINE_MEMBERS)
        or control._OwnedPrefix.identity_of(os.fstat(descriptor)) != before  # noqa: SLF001
    ):
        raise ArtifactError("public engine archive incomplete or changed")
    os.fsync(directory)


def copy_buildx(control: ModuleType, descriptor: int, timer: int, directory: int) -> None:
    """Copy only the pinned plugin to the existing owner's empty plugin directory."""
    verify_input(control, descriptor, timer, "buildx")
    before = control._OwnedPrefix.identity_of(os.fstat(descriptor))  # noqa: SLF001
    if os.listdir(directory):
        raise ArtifactError("public buildx destination is not empty")
    size, pin = _PINS["buildx"]
    _write_executable(
        control,
        timer,
        directory,
        "docker-buildx",
        cast("BinaryIO", _PreadStream(control, descriptor, timer)),
        size,
        pin,
    )
    if control._OwnedPrefix.identity_of(os.fstat(descriptor)) != before:  # noqa: SLF001
        raise ArtifactError("public buildx input changed")
    os.fsync(directory)
