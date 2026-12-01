"""Verify the two fixed public ARM64 engine inputs; this is not a runner.

The existing protected lifecycle must open and own each descriptor, supply its
original deadline and close it. This module grants no execution or image authority.
"""

from __future__ import annotations

import hashlib
import os
import stat
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from types import ModuleType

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
