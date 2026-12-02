"""Finite, read-only local portal assets from this installed package.

The declarations are source DATA. They confer no device, Core or native-role
authentication. HTTP admission and response lifetime belong to the HTTP owner.
"""

from __future__ import annotations

import os
import stat
import sys
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Final, NamedTuple

from trader_domain.portal_security import ResponseKind

if TYPE_CHECKING:
    from collections.abc import Callable

_READ_BYTES: Final = 65_536
_DIRECTORY: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
_FILE: Final = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
_OPEN: Final = os.open
_CLOSE: Final = os.close
_FSTAT: Final = os.fstat
_STAT: Final = os.stat
_READ: Final = os.read
_ISDIR: Final = stat.S_ISDIR
_ISREG: Final = stat.S_ISREG


class PortalAssetsHeldError(ValueError):
    """Fixed HOLD without file contents, paths or exception text."""

    def __init__(self) -> None:
        super().__init__("PORTAL_ASSETS_HELD")


class _Spec(NamedTuple):
    relative: tuple[str, ...]
    route: str
    sha256: str
    size: int
    media_type: str
    kind: ResponseKind


_SPECS: Final = (
    _Spec(
        ("index.html",),
        "/",
        "a40256e2aa2198d5e5bbe546c5e1aa930bb20cce10e34d8584f00eea141b8522",
        23031,
        "text/html; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        ("app.css",),
        "/static/app.82274458f24d99a0328bdd27e9f42049bac77e4aff548f38d70b50e9d381f5c7.css",
        "82274458f24d99a0328bdd27e9f42049bac77e4aff548f38d70b50e9d381f5c7",
        16771,
        "text/css; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("app.js",),
        "/static/app.3f204915348ea0ef79eb1a6c723de21fc97682b1c08d5eb0b4d0cb8fcc460b63.js",
        "3f204915348ea0ef79eb1a6c723de21fc97682b1c08d5eb0b4d0cb8fcc460b63",
        80131,
        "text/javascript; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("fonts", "ArabicSans.woff2"),
        "/static/fonts/ArabicSans.ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669.woff2",
        "ce85091f020920b65762b387b194ef59457ea5b25b760f2dcc35240a94bb8669",
        165960,
        "font/woff2",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("fonts", "OFL.txt"),
        "/static/fonts/OFL.07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96.txt",
        "07fc70bfeb985cc1a87a8587d0a0c80bab11c86c9dc3fd95b6f0cb332f983e96",
        4382,
        "text/plain; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("PROVENANCE.json",),
        "/static/PROVENANCE.b28839e1f10f0a170b8984f04bf38f673967a48a780f41df0b104668ed515917.json",
        "b28839e1f10f0a170b8984f04bf38f673967a48a780f41df0b104668ed515917",
        10422,
        "application/json",
        ResponseKind.HASHED_STATIC,
    ),
)


@dataclass(frozen=True, slots=True)
class PortalAsset:
    """One immutable payload loaded from a verified installed asset file."""

    path: str
    body: bytes = field(repr=False)
    media_type: str
    sha256: str
    size: int
    kind: ResponseKind


@dataclass(slots=True)
class _Handle:
    descriptor: int
    identity: tuple[int, ...] | None = None


def _require(*, condition: bool) -> None:
    if not condition:
        raise PortalAssetsHeldError


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    _require(condition=_ISDIR(info.st_mode))
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _open(name: str, flags: int, handles: list[_Handle], parent: int | None = None) -> int:
    native_close, native_stat, native_open = _CLOSE, _FSTAT, _OPEN
    error_kind, held_error = BaseException, RuntimeError
    handle: _Handle | None = None
    original: tuple[int, int] | None = None
    descriptor = native_open(name, flags, dir_fd=parent)
    registered = False
    try:
        info = native_stat(descriptor)
        original = info.st_dev, info.st_ino
        identity = _identity(info)
        handle = _Handle(descriptor, identity)
        handles.append(handle)
        registered = True
    except error_kind as primary:
        if not registered:
            if handle is not None and handles and handles[-1] is handle:
                handles.pop()
            try:
                if original is not None:
                    current = native_stat(descriptor)
                    if (current.st_dev, current.st_ino) != original:
                        raise held_error("PORTAL_ASSETS_OPEN_CLOSE_IDENTITY_HOLD")
                native_close(descriptor)
            except error_kind as secondary:
                raise primary from secondary
        raise
    return descriptor


def _close_owned_descriptors() -> Callable[[list[_Handle]], None]:
    """Declare this operation's native retirement before any descriptor opens."""
    native_close, native_stat = _CLOSE, _FSTAT
    error_kind, held_error = BaseException, RuntimeError
    count, add_note = len, BaseException.add_note

    def retire(handles: list[_Handle]) -> None:
        failure: BaseException | None = None
        index = count(handles) - 1
        while index >= 0:
            handle = handles[index]
            try:
                descriptor = handle.descriptor
                identity = handle.identity
                if identity is not None:
                    info = native_stat(descriptor)
                    if (info.st_dev, info.st_ino) != identity[:2]:
                        raise held_error("PORTAL_ASSETS_CLOSE_IDENTITY_HOLD")
                native_close(descriptor)
                handle.descriptor = -1
            except error_kind as error:
                if failure is None:
                    failure = error
            index -= 1
        if failure is not None:
            try:
                add_note(failure, "PORTAL_ASSETS_UNRETIRED_OWNED_FD_HOLD")
            except error_kind as secondary:
                raise failure from secondary
            raise failure

    return retire


def _finish(
    retire: Callable[[list[_Handle]], None],
) -> Callable[[list[_Handle], BaseException], None]:
    """Retain original retirement and error precedence before the operation."""
    error_kind = BaseException

    def failed(handles: list[_Handle], primary: BaseException) -> None:
        try:
            retire(handles)
        except error_kind as secondary:
            raise primary from secondary

    return failed


def _file_current(parent: int, name: str, descriptor: int, original: tuple[int, ...]) -> None:
    info = _FSTAT(descriptor)
    _require(
        condition=_ISREG(info.st_mode)
        and info.st_nlink == 1
        and _identity(info) == original
        and _identity(_STAT(name, dir_fd=parent, follow_symlinks=False)) == original
    )


def _read_bytes(descriptor: int, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size + 1
    while remaining:
        chunk = _READ(descriptor, min(_READ_BYTES, remaining))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read(root_fd: int, spec: _Spec) -> bytes:
    """Read an original declaration under an already anchored static directory."""
    _require(condition=type(root_fd) is int and type(spec) is _Spec)
    close_descriptors = _close_owned_descriptors()
    finish = _finish(close_descriptors)
    native_stat = _FSTAT
    handles: list[_Handle] = []
    directories: list[tuple[int, str, int, tuple[int, ...]]] = []
    parent = root_fd
    try:
        info = native_stat(root_fd)
        root_identity = _directory_identity(info)
        for name in spec.relative[:-1]:
            descriptor = _open(name, _DIRECTORY, handles, parent)
            identity = _directory_identity(_FSTAT(descriptor))
            directories.append((parent, name, descriptor, identity))
            parent = descriptor
        name = spec.relative[-1]
        descriptor = _open(name, _FILE, handles, parent)
        original = _identity(_FSTAT(descriptor))
        _file_current(parent, name, descriptor, original)
        _require(condition=original[6] == spec.size)
        body = _read_bytes(descriptor, spec.size)
        _file_current(parent, name, descriptor, original)
        _require(condition=len(body) == spec.size and sha256(body).hexdigest() == spec.sha256)
        for anchor, name, descriptor, identity in directories:
            _require(
                condition=_directory_identity(_FSTAT(descriptor)) == identity
                and _directory_identity(_STAT(name, dir_fd=anchor, follow_symlinks=False))
                == identity
            )
        _require(condition=_directory_identity(_FSTAT(root_fd)) == root_identity)
    except BaseException as primary:
        finish(handles, primary)
        raise
    else:
        close_descriptors(handles)
        return body


def _anchors(
    handles: list[_Handle], *, packaged_parts: tuple[str, ...] = ("static",)
) -> list[tuple[int, str, int, tuple[int, ...]]]:
    _require(
        condition=type(packaged_parts) is tuple
        and bool(packaged_parts)
        and all(
            type(name) is str
            and name not in ("", ".", "..")
            and "/" not in name
            and "\\" not in name
            for name in packaged_parts
        )
    )
    path = Path(__file__).parent
    _require(condition=path.is_absolute() and ".." not in path.parts)
    root = _open("/", _DIRECTORY, handles)
    anchors = [(root, "/", root, _directory_identity(_FSTAT(root)))]
    parent = root
    for name in (*path.parts[1:], *packaged_parts):
        descriptor = _open(name, _DIRECTORY, handles, parent)
        anchors.append((parent, name, descriptor, _directory_identity(_FSTAT(descriptor))))
        parent = descriptor
    return anchors


def _load(
    specs: tuple[_Spec, ...] | None = None, *, packaged_parts: tuple[str, ...] = ("static",)
) -> tuple[PortalAsset, ...]:
    _require(condition=sys.platform == "linux")
    close_descriptors = _close_owned_descriptors()
    finish = _finish(close_descriptors)
    handles: list[_Handle] = []
    try:
        anchors = _anchors(handles, packaged_parts=packaged_parts)
        result: list[PortalAsset] = []
        for spec in _SPECS if specs is None else specs:
            body = _read(anchors[-1][2], spec)
            asset = PortalAsset(
                spec.route, body, spec.media_type, spec.sha256, spec.size, spec.kind
            )
            result.append(asset)
        for parent, name, descriptor, identity in anchors:
            _require(
                condition=_directory_identity(_FSTAT(descriptor)) == identity
                and _directory_identity(_STAT(name, dir_fd=parent, follow_symlinks=False))
                == identity
            )
    except BaseException as primary:
        finish(handles, primary)
        raise
    else:
        close_descriptors(handles)
        return tuple(result)


class PortalAssets:
    """Verify the six files at load, then select their immutable payloads by route."""

    __slots__ = ("_entries",)

    def __init__(self) -> None:
        try:
            self._entries = _load()
        except OSError as primary:
            raise PortalAssetsHeldError from primary

    def select(self, path: str) -> PortalAsset | None:
        if type(path) is not str:
            raise PortalAssetsHeldError
        return next((asset for asset in self._entries if asset.path == path), None)
