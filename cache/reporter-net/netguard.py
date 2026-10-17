"""Throwaway pytest plugin for the verify run: refuse and record any connection or name lookup
that leaves the loopback interface. Loaded with PYTEST_PLUGINS=netguard and PYTHONPATH=.cache/verify
(nested pytest runs inherit both). Not part of the product; lives under the git-ignored .cache/.

Writes one line per event to .cache/verify/netguard-<pid>.log:
  OK   <kind> <host>:<port>     a loopback connection / lookup that was allowed
  DENY <kind> <host>:<port>     a non-loopback attempt (also raised as OSError in the test)
"""

import asyncio
import ipaddress
import os
import socket
from pathlib import Path
from typing import Any

LOG = Path(__file__).resolve().parent / f"netguard-{os.getpid()}.log"
LOOPBACK_NAMES = {"localhost", "localhost.localdomain", ""}


def _note(kind: str, verdict: str, host: object, port: object) -> None:
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{verdict} {kind} {host}:{port}\n")


def _is_loopback(host: object) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    text = str(host)
    if text.lower() in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(text.split("%")[0]).is_loopback
    except ValueError:
        return False


def _check(kind: str, address: Any) -> None:
    if isinstance(address, tuple) and address:
        host, port = address[0], address[1] if len(address) > 1 else None
        if _is_loopback(host):
            _note(kind, "OK  ", host, port)
            return
        _note(kind, "DENY", host, port)
        raise OSError(f"netguard: non-loopback {kind} to {host}:{port} refused")
    _note(kind, "OK  ", address, None)  # AF_UNIX path or similar: not a network address


_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


def _connect(self: socket.socket, address: Any) -> None:
    _check("connect", address)
    return _real_connect(self, address)


def _connect_ex(self: socket.socket, address: Any) -> int:
    _check("connect_ex", address)
    return _real_connect_ex(self, address)


def _getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
    if not _is_loopback(host):
        _note("getaddrinfo", "DENY", host, args[0] if args else None)
        raise socket.gaierror(socket.EAI_NONAME, f"netguard: lookup of {host} refused")
    _note("getaddrinfo", "OK  ", host, args[0] if args else None)
    return _real_getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _connect  # type: ignore[method-assign]
socket.socket.connect_ex = _connect_ex  # type: ignore[method-assign]
socket.getaddrinfo = _getaddrinfo  # type: ignore[assignment]

if hasattr(asyncio, "windows_events"):
    from asyncio import windows_events

    _real_iocp_connect = windows_events.IocpProactor.connect

    def _iocp_connect(self: Any, conn: Any, address: Any) -> Any:
        _check("iocp_connect", address)
        return _real_iocp_connect(self, conn, address)

    windows_events.IocpProactor.connect = _iocp_connect  # type: ignore[method-assign]
