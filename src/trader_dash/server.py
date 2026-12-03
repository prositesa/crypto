"""The original L12 HTTPS listener, using the installed portal and protected TLS pair.

The launcher ABI is python -I -B -m trader_dash --bootstrap /etc/trader/bootstrap.toml.
Root selects the release and drops to portal1002. This module reads public config,
opens no provider/credential store, trusts no proxy headers and exposes no plaintext.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import ssl
import stat
import sys
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

import uvicorn

from trader_dash.app import create_app
from trader_dash.process_guard import guard_process
from trader_domain.portal_security import DEFAULT_REQUEST_POLICY, PortalRequestPolicy

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from starlette.types import ASGIApp

_PORTAL_UID: Final = 1002
_DEPLOY_UID: Final = 1003
_BOOTSTRAP: Final = Path("/etc/trader/bootstrap.toml")
_TLS_DIRECTORY: Final = Path("/data/portal/tls")
_MAX_FILE_BYTES: Final = 65_536
_PRIVATE_DIRECTORY_MODE: Final = 0o700
_PRIVATE_FILE_MODE: Final = 0o600
_PORT_MIN: Final = 1024
_PORT_MAX: Final = 49_151
_SUN_PATH_BYTES: Final = 108
_DIRECTORY: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
_FILE: Final = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK


class PortalServerHeldError(ValueError):
    def __init__(self) -> None:
        super().__init__("PORTAL_SERVER_HELD")


def _require(*, condition: bool) -> None:
    if not condition:
        raise PortalServerHeldError


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _open_owned(name: str, flags: int, parent: int | None) -> tuple[int, os.stat_result]:
    descriptor = os.open(name, flags, dir_fd=parent)
    try:
        return descriptor, os.fstat(descriptor)
    except BaseException as primary:
        try:
            os.close(descriptor)
        except BaseException as secondary:
            raise primary from secondary
        raise


def _retire_files(owned: list[tuple[int, tuple[int, ...]]]) -> None:
    failure: BaseException | None = None
    for descriptor, identity in reversed(owned):
        try:
            _require(condition=_identity(os.fstat(descriptor)) == identity)
            os.close(descriptor)
        except BaseException as error:  # noqa: BLE001 -- Attempt every actual owned FD, retaining the first failure.
            if failure is None:
                failure = error
    if failure is not None:
        raise failure


@contextmanager
def _protected_file(path: Path, *, private: bool) -> Iterator[int]:
    """Hold no-follow ancestry and the actual file until its consuming read finishes."""
    _require(condition=path.is_absolute() and bool(path.name) and ".." not in path.parts)
    owned: list[tuple[int, tuple[int, ...]]] = []
    parent: int | None = None
    primary: BaseException | None = None
    try:
        for name in ("/", *path.parts[1:-1]):
            descriptor, info = _open_owned(name, _DIRECTORY, parent)
            owned.append((descriptor, _identity(info)))
            _require(
                condition=stat.S_ISDIR(info.st_mode)
                and info.st_uid in (0, _PORTAL_UID, _DEPLOY_UID)
                and stat.S_IMODE(info.st_mode) & 0o022 == 0
            )
            parent = descriptor
        if private:
            directory = os.fstat(owned[-1][0])
            _require(
                condition=directory.st_uid == _PORTAL_UID
                and stat.S_IMODE(directory.st_mode) == _PRIVATE_DIRECTORY_MODE
            )
        descriptor, info = _open_owned(path.name, _FILE, parent)
        owned.append((descriptor, _identity(info)))
        _require(
            condition=stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1
            and 0 < info.st_size <= _MAX_FILE_BYTES
            and (
                info.st_uid == _PORTAL_UID and stat.S_IMODE(info.st_mode) == _PRIVATE_FILE_MODE
                if private
                else info.st_uid in (0, _DEPLOY_UID) and stat.S_IMODE(info.st_mode) & 0o022 == 0
            )
        )
        yield descriptor
        for index, (actual_fd, identity) in enumerate(owned):
            _require(condition=_identity(os.fstat(actual_fd)) == identity)
            name = "/" if index == 0 else path.parts[index]
            current = os.stat(
                name, dir_fd=None if index == 0 else owned[index - 1][0], follow_symlinks=False
            )
            _require(condition=_identity(current) == identity)
        after = os.fstat(descriptor)
        _require(
            condition=after.st_size == info.st_size
            and after.st_mtime_ns == info.st_mtime_ns
            and after.st_ctime_ns == info.st_ctime_ns
            and after.st_nlink == 1
        )
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            _retire_files(owned)
        except BaseException as secondary:
            if primary is not None and secondary is not primary:
                raise primary from secondary
            raise


@dataclass(frozen=True)
class ServerSettings:
    host: str
    port: int
    core_path: Path
    tls_directory: Path = _TLS_DIRECTORY

    def __post_init__(self) -> None:
        # This matches the actual DashboardSection constructor, not a new public bind ABI.
        _require(
            condition=self.host in {"127.0.0.1", "172.31.0.2"}
            and type(self.port) is int
            and _PORT_MIN <= self.port <= _PORT_MAX
            and self.core_path.is_absolute()
            and self.core_path.name == "core.sock"
            and ".." not in self.core_path.parts
            and self.tls_directory.is_absolute()
        )

    def request_policy(self) -> PortalRequestPolicy:
        return PortalRequestPolicy(
            f"{self.host}:{self.port}", DEFAULT_REQUEST_POLICY.allowed_clients
        )


def read_settings(path: Path) -> ServerSettings:
    """Read only the public launcher fields consumed by the isolated portal satellite."""
    with _protected_file(path, private=False) as descriptor:
        data = os.read(descriptor, _MAX_FILE_BYTES + 1)
        _require(condition=len(data) == os.fstat(descriptor).st_size <= _MAX_FILE_BYTES)
        document = tomllib.loads(data.decode("utf-8"))
    dashboard, paths, ipc = document.get("dashboard"), document.get("paths"), document.get("ipc")
    _require(condition=type(dashboard) is dict and type(paths) is dict and type(ipc) is dict)
    if not isinstance(dashboard, dict) or not isinstance(paths, dict) or not isinstance(ipc, dict):
        raise PortalServerHeldError
    host, port, run_dir = (
        dashboard.get("host", "127.0.0.1"),
        dashboard.get("port"),
        paths.get("run_dir"),
    )
    _require(
        condition=type(host) is str
        and type(port) is int
        and type(run_dir) is str
        and ipc.get("kind") == "unix_socket"
    )
    if not isinstance(host, str) or type(port) is not int or not isinstance(run_dir, str):
        raise PortalServerHeldError
    root = Path(run_dir)
    _require(condition=root.is_absolute() and ".." not in root.parts)
    selected = ipc.get("socket_path")
    _require(condition=selected is None or type(selected) is str)
    core_path = root / "core.sock" if selected is None else Path(str(selected))
    _require(
        condition=core_path != root
        and core_path.is_relative_to(root)
        and len(os.fsencode(core_path)) < _SUN_PATH_BYTES
    )
    settings = ServerSettings(host, port, core_path)
    # Match the real kernel ephemeral-port exclusion of the existing Core bootstrap reader.
    low, high = map(
        int, Path("/proc/sys/net/ipv4/ip_local_port_range").read_text(encoding="utf-8").split()
    )
    _require(condition=not low <= settings.port <= high)
    return settings


def _tls_context(directory: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.options |= ssl.OP_NO_COMPRESSION
    with (
        _protected_file(directory / "cert.pem", private=True) as certificate,
        _protected_file(directory / "key.pem", private=True) as key,
    ):
        # The stdlib consumes only these still-owned native FDs, never a reopened pathname.
        context.load_cert_chain(f"/proc/self/fd/{certificate}", f"/proc/self/fd/{key}")
    return context


_TLS_INPUT_FD: Final = 7
_TLS_INPUT_MODE: Final = 0o400
_TLS_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
_TLS_CHUNK: Final = 8192


def _inherited_tls_context() -> ssl.SSLContext:
    """Consume Root's actual inherited leaf-only FD7 at native1002.

    Root's persistent0600 key and CA-private material are never opened here.
    Inherited read capability does not imply permission to reopen its Root inode
    through /proc. Only an anonymous private1002 staging FD bridges stdlibSSL's
    pathname ABI; it and7 retire before the server can listen.
    """
    owned: list[int] = [_TLS_INPUT_FD]
    material = bytearray()
    primary: BaseException | None = None
    try:
        _require(
            condition=os.getresuid() == (_PORTAL_UID,) * 3 and os.getresgid() == (_PORTAL_UID,) * 3
        )
        guard_process()
        info, flags = os.fstat(_TLS_INPUT_FD), fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GETFL)
        _require(
            condition=(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == 0
                and info.st_gid == 0
                and stat.S_IMODE(info.st_mode) == _TLS_INPUT_MODE
                and info.st_nlink == 0
                and 0 < info.st_size <= _MAX_FILE_BYTES
                and flags & os.O_ACCMODE == os.O_RDONLY
                and not flags & os.O_PATH
                and fcntl.fcntl(_TLS_INPUT_FD, fcntl.F_GET_SEALS) == _TLS_SEALS
            )
        )
        identity = _identity(info)
        while len(material) < info.st_size:
            part = os.pread(
                _TLS_INPUT_FD, min(_TLS_CHUNK, info.st_size - len(material)), len(material)
            )
            _require(condition=bool(part))
            material.extend(part)
            part = b""
        _require(condition=_identity(os.fstat(_TLS_INPUT_FD)) == identity)
        staging = os.memfd_create("portal-leaf-tls", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        owned.append(staging)
        view = memoryview(material)
        try:
            while view:
                written = os.write(staging, view)
                _require(condition=written > 0)
                view = view[written:]
        finally:
            view.release()
        os.fchmod(staging, 0o400)
        fcntl.fcntl(staging, fcntl.F_ADD_SEALS, _TLS_SEALS)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION
        context.load_cert_chain(f"/proc/self/fd/{staging}")
    except BaseException as error:
        primary = error
        raise
    else:
        return context
    finally:
        material[:] = bytes(len(material))
        cleanup: BaseException | None = None
        for descriptor in reversed(owned):
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Attempt every actual owned FD, retaining primary.
                if cleanup is None:
                    cleanup = error
        if cleanup is not None:
            if primary is not None:
                raise primary from cleanup
            raise cleanup


def build_server(
    settings: ServerSettings, application: ASGIApp, *, tls_context: ssl.SSLContext | None = None
) -> uvicorn.Server:
    """Compose the real listener around the explicit concrete ASGI resource owner."""
    context = _tls_context(settings.tls_directory) if tls_context is None else tls_context

    def selected_context(
        _config: uvicorn.Config, _default: Callable[[], ssl.SSLContext]
    ) -> ssl.SSLContext:
        return context

    config = uvicorn.Config(
        application,
        host=settings.host,
        port=settings.port,
        loop="asyncio",
        http="h11",
        ws="none",
        lifespan="on",
        interface="asgi3",
        workers=1,
        proxy_headers=False,
        forwarded_allow_ips="",
        access_log=False,
        log_config=None,
        log_level="critical",
        server_header=False,
        date_header=False,
        limit_concurrency=16,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=20,
        h11_max_incomplete_event_size=8_192,
        ssl_context_factory=selected_context,
    )
    config.load()
    _require(condition=config.is_ssl and config.ssl is context)
    return uvicorn.Server(config)


def main(arguments: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Local paired HTTPS portal")
    parser.add_argument("--bootstrap", type=Path, default=_BOOTSTRAP)
    options = parser.parse_args(arguments)
    try:
        _require(
            condition=sys.platform == "linux"
            and os.getresuid() == (_PORTAL_UID,) * 3
            and os.getresgid() == (_PORTAL_UID,) * 3
        )
        settings = read_settings(options.bootstrap)
        context = _inherited_tls_context()
        application = create_app(settings.core_path, settings.request_policy())
        build_server(settings, application, tls_context=context).run()
    except (OSError, ValueError):
        return 78
    return 0
