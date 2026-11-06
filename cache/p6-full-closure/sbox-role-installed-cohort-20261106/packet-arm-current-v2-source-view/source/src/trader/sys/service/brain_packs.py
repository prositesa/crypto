"""B8 private content-addressed pack files, owned by the existing Core service.

An actual held directory FD/flock, canonical native EvidencePack and both hashes
are required. Existing objects are never overwritten or repaired. Publication
acknowledges file+directory fsync; uncertainty latches this owner. No DB, secret,
network, readiness or signing authority. Production factory separately requires
CoreUID1001; unit FD mechanics under another uid do not prove IMAGE provisioning.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import stat
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from trader_domain.brain_pack import MAX_PACK_BYTES, EvidencePack, pack_bytes

if TYPE_CHECKING:
    from pathlib import Path
    from types import TracebackType

_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
_CREATE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_MODE = 0o600
_DIRECTORY_MODE = 0o700
_DIGEST_CHARS = 64
_sync = os.fsync
_write = os.write


class PackStoreError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PACK_STORE_REFUSED")


@dataclass(frozen=True, slots=True)
class StoredPack:
    content_sha256: str
    file_sha256: str
    pack_ref: str


def _name(digest: str) -> str:
    if (
        type(digest) is not str
        or len(digest) != _DIGEST_CHARS
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise PackStoreError
    return digest + ".json"


def _pack(data: bytes, digest: str) -> EvidencePack:
    if not 0 < len(data) <= MAX_PACK_BYTES:
        raise PackStoreError
    native = EvidencePack.model_validate_json(data)
    if (
        native.self_review is not None
        or native.content_sha256() != digest
        or pack_bytes(native) != data
    ):
        raise PackStoreError
    return native


class PackStore:
    def __init__(self, directory: Path) -> None:
        self.path = directory
        self._owner = os.geteuid()
        self._fd: int | None = None
        self._identity: tuple[int, int] | None = None
        self._counter = 0
        self._broken = False
        if not directory.is_absolute() or directory.resolve(strict=True) != directory:
            raise PackStoreError
        try:
            fd = os.open(directory, _DIRECTORY)
            self._fd = fd
            self._directory(os.fstat(fd))
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            info = os.fstat(fd)
            self._identity = (info.st_dev, info.st_ino)
            self._current()
        except BaseException:
            self.close()
            raise

    @property
    def broken(self) -> bool:
        return self._broken

    def _directory(self, info: os.stat_result) -> None:
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != self._owner
            or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
        ):
            raise PackStoreError

    def _current(self) -> int:
        if self._broken or self._fd is None or self._identity is None:
            raise PackStoreError
        self._directory(os.fstat(self._fd))
        try:
            info = self.path.lstat()
        except OSError:
            raise PackStoreError from None
        self._directory(info)
        if (info.st_dev, info.st_ino) != self._identity or self.path.resolve(
            strict=True
        ) != self.path:
            raise PackStoreError
        held = os.fstat(self._fd)
        if (held.st_dev, held.st_ino) != self._identity:
            raise PackStoreError
        return self._fd

    def _regular(self, info: os.stat_result) -> None:
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != self._owner
            or stat.S_IMODE(info.st_mode) != _FILE_MODE
            or info.st_nlink != 1
            or not 0 < info.st_size <= MAX_PACK_BYTES
        ):
            raise PackStoreError

    def _read(self, name: str) -> bytes:
        directory = self._current()
        descriptor = os.open(name, _READ, dir_fd=directory)
        try:
            info = os.fstat(descriptor)
            self._regular(info)
            chunks = []
            remaining = MAX_PACK_BYTES + 1
            while remaining:
                block = os.read(descriptor, remaining)
                if not block:
                    break
                chunks.append(block)
                remaining -= len(block)
            current = os.stat(name, dir_fd=directory, follow_symlinks=False)
            self._regular(current)
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                raise PackStoreError
            self._current()
            return b"".join(chunks)
        finally:
            os.close(descriptor)

    def get(self, digest: str) -> EvidencePack | None:
        name = _name(digest)
        try:
            try:
                data = self._read(name)
            except FileNotFoundError:
                return None
            return _pack(data, digest)
        except (OSError, ValueError, RuntimeError):
            self._broken = True
            raise PackStoreError from None

    def _partial(self, name: str, identity: tuple[int, int]) -> None:
        if self._fd is None:
            raise PackStoreError
        try:
            info = os.stat(name, dir_fd=self._fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if (
            (info.st_dev, info.st_ino) != identity
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != self._owner
        ):
            raise PackStoreError
        os.unlink(name, dir_fd=self._fd)

    def _fill(self, descriptor: int, payload: bytes) -> None:
        info = os.fstat(descriptor)
        os.fchmod(descriptor, _FILE_MODE)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != self._owner or info.st_nlink != 1:
            raise PackStoreError
        offset = 0
        while offset < len(payload):
            count = _write(descriptor, payload[offset:])
            if count <= 0:
                raise PackStoreError
            offset += count
        _sync(descriptor)

    def put(self, pack: EvidencePack) -> StoredPack:
        if type(pack) is not EvidencePack:
            raise PackStoreError
        try:
            native = EvidencePack.model_validate(
                pack.model_dump(mode="python", warnings="error"), strict=True
            )
            digest = native.content_sha256()
            name = _name(digest)
            payload = pack_bytes(native)
            _pack(payload, digest)
        except (ValueError, TypeError, ArithmeticError):
            raise PackStoreError from None
        partial: tuple[str, tuple[int, int]] | None = None
        try:
            directory = self._current()
            try:
                existing = self._read(name)
            except FileNotFoundError:
                existing = None
            if existing is None:
                self._counter += 1
                temp = f".pack.{os.getpid()}.{self._counter}"
                descriptor = os.open(temp, _CREATE, _FILE_MODE, dir_fd=directory)
                try:
                    info = os.fstat(descriptor)
                    partial = (temp, (info.st_dev, info.st_ino))
                    self._fill(descriptor, payload)
                finally:
                    os.close(descriptor)
                self._current()
                with suppress(FileExistsError):
                    os.link(
                        temp,
                        name,
                        src_dir_fd=directory,
                        dst_dir_fd=directory,
                        follow_symlinks=False,
                    )
                self._partial(*partial)
                partial = None
                existing = self._read(name)
            if existing != payload:
                raise PackStoreError
            _pack(existing, digest)
            _sync(directory)
            self._current()
            return StoredPack(digest, hashlib.sha256(payload).hexdigest(), native.pack_ref)
        except (OSError, ValueError, RuntimeError):
            self._broken = True
            raise PackStoreError from None
        finally:
            if partial is not None:
                try:
                    self._partial(*partial)
                except (OSError, RuntimeError):
                    self._broken = True
                    raise PackStoreError from None

    def close(self) -> None:
        descriptor, self._fd = self._fd, None
        if descriptor is not None:
            os.close(descriptor)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        _error: BaseException | None,
        _trace: TracebackType | None,
    ) -> None:
        self.close()
