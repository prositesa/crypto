"""Finite, read-only local portal assets from this installed package.

The declarations are source DATA. They confer no device, Core or native-role
authentication. HTTP admission and response lifetime belong to the HTTP owner.
"""

from __future__ import annotations

import inspect
import os
import stat
import sys
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Final, NamedTuple

from trader_domain.portal_security import ResponseKind

_ABSENT: Final = object()
_READ_BYTES: Final = 65_536
_DIRECTORY: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
_FILE: Final = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
_OPEN: Final = os.open
_CLOSE: Final = os.close
_FSTAT: Final = os.fstat
_STAT: Final = os.stat
_READ: Final = os.read
_GETATTR: Final = inspect.getattr_static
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
        "a5a462e4aae4357790eca7de8002e8e56741676e24d552565c8aee47318ad41e",
        11477,
        "text/html; charset=utf-8",
        ResponseKind.SHELL,
    ),
    _Spec(
        ("app.css",),
        "/static/app.d42250794fd630e17fe5eb0b353b87730f4fafc7134afc7c662623f2a20cc9da.css",
        "d42250794fd630e17fe5eb0b353b87730f4fafc7134afc7c662623f2a20cc9da",
        11945,
        "text/css; charset=utf-8",
        ResponseKind.HASHED_STATIC,
    ),
    _Spec(
        ("app.js",),
        "/static/app.ade5dd008f28f825e4a530105efc51b9564596eb0b7ec45b1ab91375151ec642.js",
        "ade5dd008f28f825e4a530105efc51b9564596eb0b7ec45b1ab91375151ec642",
        18611,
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
        "/static/PROVENANCE.2eb296b7f6b6dc48e2929be225390d85d956244faf4fb36287440a5b51a68776.json",
        "2eb296b7f6b6dc48e2929be225390d85d956244faf4fb36287440a5b51a68776",
        6899,
        "application/json",
        ResponseKind.HASHED_STATIC,
    ),
)


@dataclass(frozen=True, slots=True)
class PortalAsset:
    """One immutable payload; only its original bundle admits this object."""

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
    descriptor = _OPEN(name, flags, dir_fd=parent)
    handle = _Handle(descriptor)
    handles.append(handle)
    handle.identity = _identity(_FSTAT(descriptor))
    return descriptor


def _close_all(handles: list[_Handle]) -> None:
    failure: BaseException | None = None
    for handle in reversed(handles):
        try:
            if handle.identity is not None:
                current = _identity(_FSTAT(handle.descriptor))
                _require(condition=current[:2] == handle.identity[:2])
            _CLOSE(handle.descriptor)
        except BaseException as error:  # noqa: BLE001 -- All owned descriptors must be attempted; retain the original failure.
            if failure is None:
                failure = error
            else:
                failure.add_note("PORTAL_ASSETS_SECONDARY_CLOSE_HOLD")
    if failure is not None:
        raise failure


def _finish(handles: list[_Handle], primary: BaseException) -> None:
    try:
        _close_all(handles)
    except BaseException as secondary:
        raise primary from secondary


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
        _ORIGINAL_ORIGIN()
        try:
            chunk = _READ(descriptor, min(_READ_BYTES, remaining))
        except BaseException as primary:
            try:
                _ORIGINAL_ORIGIN()
            except BaseException as secondary:
                raise primary from secondary
            raise
        _ORIGINAL_ORIGIN()
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read(root_fd: int, spec: _Spec) -> bytes:
    """Read an original declaration under an already anchored static directory."""
    if _origin is not _ORIGINAL_ORIGIN or _ORIGINAL_ORIGIN.__code__ is not _ORIGINAL_ORIGIN_CODE:
        raise PortalAssetsHeldError
    _ORIGINAL_ORIGIN()
    _require(
        condition=type(root_fd) is int
        and type(spec) is _Spec
        and any(spec is original for original in _SPECS)
    )
    root_identity = _directory_identity(_FSTAT(root_fd))
    handles: list[_Handle] = []
    directories: list[tuple[int, str, int, tuple[int, ...]]] = []
    parent = root_fd
    try:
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
        _ORIGINAL_ORIGIN()
    except BaseException as primary:
        _finish(handles, primary)
        raise
    else:
        _close_all(handles)
        return body


def _anchors(handles: list[_Handle]) -> list[tuple[int, str, int, tuple[int, ...]]]:
    path = Path(__file__).parent
    _require(condition=path.is_absolute() and ".." not in path.parts)
    root = _open("/", _DIRECTORY, handles)
    anchors = [(root, "/", root, _directory_identity(_FSTAT(root)))]
    parent = root
    for name in (*path.parts[1:], "static"):
        descriptor = _open(name, _DIRECTORY, handles, parent)
        anchors.append((parent, name, descriptor, _directory_identity(_FSTAT(descriptor))))
        parent = descriptor
    return anchors


def _load() -> tuple[tuple[_Spec, PortalAsset, bytes], ...]:
    _ORIGINAL_ORIGIN()
    _require(condition=sys.platform == "linux")
    handles: list[_Handle] = []
    try:
        anchors = _anchors(handles)
        result: list[tuple[_Spec, PortalAsset, bytes]] = []
        for spec in _SPECS:
            body = _read(anchors[-1][2], spec)
            asset = PortalAsset(
                spec.route, body, spec.media_type, spec.sha256, spec.size, spec.kind
            )
            result.append((spec, asset, body))
        for parent, name, descriptor, identity in anchors:
            _require(
                condition=_directory_identity(_FSTAT(descriptor)) == identity
                and _directory_identity(_STAT(name, dir_fd=parent, follow_symlinks=False))
                == identity
            )
        _ORIGINAL_ORIGIN()
    except BaseException as primary:
        _finish(handles, primary)
        raise
    else:
        _close_all(handles)
        return tuple(result)


class PortalAssets:
    """Read exactly the six declared assets, then retain only immutable bytes."""

    __slots__ = ("_entries", "_original")

    def __init__(self) -> None:
        if (
            _origin is not _ORIGINAL_ORIGIN
            or _ORIGINAL_ORIGIN.__code__ is not _ORIGINAL_ORIGIN_CODE
        ):
            raise PortalAssetsHeldError
        _ORIGINAL_ORIGIN()
        try:
            self._entries = _load()
        except OSError as primary:
            raise PortalAssetsHeldError from primary
        self._original = self._entries

    def select(self, path: str) -> PortalAsset | None:
        if (
            _origin is not _ORIGINAL_ORIGIN
            or _ORIGINAL_ORIGIN.__code__ is not _ORIGINAL_ORIGIN_CODE
        ):
            raise PortalAssetsHeldError
        _ORIGINAL_ORIGIN()
        _require(condition=type(self) is PortalAssets and self._entries is self._original)
        if type(path) is not str:
            raise PortalAssetsHeldError
        for _, asset, _ in self._entries:
            self.check(asset)
            if path == asset.path:
                return asset
        return None

    def check(self, asset: PortalAsset) -> None:
        if (
            _origin is not _ORIGINAL_ORIGIN
            or _ORIGINAL_ORIGIN.__code__ is not _ORIGINAL_ORIGIN_CODE
        ):
            raise PortalAssetsHeldError
        _ORIGINAL_ORIGIN()
        _require(condition=type(self) is PortalAssets and self._entries is self._original)
        for spec, owned, body in self._entries:
            if asset is owned:
                _require(
                    condition=type(asset) is PortalAsset
                    and type(asset.path) is str
                    and asset.path == spec.route
                    and asset.body is body
                    and type(asset.media_type) is str
                    and asset.media_type == spec.media_type
                    and type(asset.sha256) is str
                    and asset.sha256 == spec.sha256
                    and type(asset.size) is int
                    and asset.size == spec.size
                    and asset.kind is spec.kind
                )
                return
        raise PortalAssetsHeldError


def _origin() -> None:
    """Check only the finite declaring surface actually consumed by this owner."""
    if _origin is not _ORIGINAL_ORIGIN or _origin.__code__ is not _ORIGINAL_ORIGIN_CODE:
        raise PortalAssetsHeldError
    if not (
        _SPECS is _ORIGINAL_SPECS
        and os.open is _OPEN
        and os.close is _CLOSE
        and os.fstat is _FSTAT
        and os.stat is _STAT
        and os.read is _READ
        and inspect.getattr_static is _GETATTR
        and stat.S_ISDIR is _ISDIR
        and stat.S_ISREG is _ISREG
    ):
        raise PortalAssetsHeldError
    for function, code, bindings in _DECLARATIONS:
        if not (
            function.__code__ is code
            and all(function.__globals__.get(name, _ABSENT) is value for name, value in bindings)
        ):
            raise PortalAssetsHeldError
    for owner, name, definition in _METHODS:
        if _GETATTR(owner, name, _ABSENT) is not definition:
            raise PortalAssetsHeldError


_ORIGINAL_ORIGIN: Final = _origin
_ORIGINAL_ORIGIN_CODE: Final = _origin.__code__
_ORIGINAL_SPECS: Final = _SPECS
_METHODS: Final = tuple(
    (owner, name, _GETATTR(owner, name))
    for owner, names in (
        (
            PortalAssets,
            ("__init__", "select", "check", "_entries", "_original", "__getattribute__"),
        ),
        (
            PortalAsset,
            (
                "__init__",
                "path",
                "body",
                "media_type",
                "sha256",
                "size",
                "kind",
                "__getattribute__",
            ),
        ),
        (_Spec, ("relative", "route", "sha256", "size", "media_type", "kind", "__getattribute__")),
        (_Handle, ("__init__", "descriptor", "identity", "__getattribute__")),
    )
    for name in names
)
_DECLARATIONS: Final = tuple(
    (
        function,
        function.__code__,
        tuple(
            (name, function.__globals__.get(name, _ABSENT))
            for name in function.__code__.co_names
            if name != "_DECLARATIONS"
        ),
    )
    for function in (
        _require,
        _identity,
        _directory_identity,
        _open,
        _close_all,
        _finish,
        _file_current,
        _read_bytes,
        _read,
        _anchors,
        _load,
        PortalAsset.__init__,
        _Handle.__init__,
        PortalAssets.__init__,
        PortalAssets.select,
        PortalAssets.check,
        _origin,
    )
)
