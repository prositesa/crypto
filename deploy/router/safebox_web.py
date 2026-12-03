"""Original IMAGE sbweb child/lifecycle glue; TLS transport is never slot health.

The Root slot owner supplies its already-verified interpreter and one measured
absolute startup deadline. No key, trust material or path arrives from a frame.
The engineering TLS paths below have no producer yet: absent inputs stay HELD.
"""

from __future__ import annotations

# ruff: noqa: INP001, SLF001 -- Standalone fixed IMAGE adapter to the original native owner/server primitives.
import asyncio
import ctypes
import errno
import hashlib
import os
import re
import resource
import select
import socket
import ssl
import stat
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_safebox.approve.web import HttpRequest, Page, Response

ADDRESS: Final = ("172.31.2.2", 844)
TLS_ROOT: Final = Path("/data/sb/trust/sbweb-tls")
MODULE: Final = Path("/usr/local/lib/trader-vps/safebox_web.py")
HEALTH_PATH: Final = "/_root-health"
HEALTH_BODY: Final = b'{"sbweb_tls":"SERVING"}\n'
_UID: Final = 1012
_MAX_CERT: Final = 65536
_MAX_HTTP: Final = 16384
_PROGRAM_MODE: Final = 0o555
_CAPACITY: Final = 64
_CAP_FIELDS: Final = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
_ENV: Final = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/", "MALLOC_ARENA_MAX": "2"}


class WebHeld(ValueError):  # noqa: N818 -- Fixed Root caller ABI, no external text or exception details.
    """Closed, data-free native transport refusal, never a READY word."""


@dataclass(frozen=True, slots=True)
class TlsFiles:
    """Fixed proposed private-store inputs, UNQUALIFIED until actually provisioned."""

    cert: Path = TLS_ROOT / "cert.pem"
    key: Path = TLS_ROOT / "key.pem"
    ca: Path = TLS_ROOT / "ca.pem"


@dataclass(frozen=True, slots=True)
class WebObservation:
    pid: int
    start_ticks: int
    uid: tuple[int, int, int, int]
    certificate_sha256: str
    tls_version: str
    address: tuple[str, int]
    at_ns: int


class _Clock(Protocol):
    @staticmethod
    def mono_ns() -> int: ...


class _Group(Protocol):
    pid: int | None
    pidfd: int | None
    start: int | None
    bound: bool

    def bind(self) -> None: ...
    def observe_terminal(self) -> bool: ...


class _Child(Protocol):
    pid: int
    log_fd: int
    pid_fd: int | None


class Kernel(Protocol):
    NativeClock: type[_Clock]
    _HelperGroup: Callable[[], _Group]

    def _fork_exec(
        self,
        argv: tuple[str, ...],
        cwd: Path,
        env: Mapping[str, str],
        incoming: int | None,
        *,
        track_pidfd: bool,
        helper_group: _Group,
    ) -> _Child: ...

    def _proc_group_record(self, pid: int) -> tuple[int, int, int, int]: ...
    def _sbox_group_reap(
        self, group: _Group, child: _Child | None, deadline: int | None, previous: int
    ) -> None: ...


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


def _close_fds(descriptors: tuple[int, ...]) -> None:
    primary = sys.exception()
    failures: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Retire every owned FD and retain the first operational failure.
                failures.append(error)
    if failures:
        debt = BaseExceptionGroup("SBOX_WEB_FD_RETIREMENT_UNCONFIRMED", failures)
        if primary is not None:
            raise primary from debt
        raise debt


def _held(path: Path, *, private: bool = False) -> int:
    parents: list[int] = []
    links: list[tuple[int, str, int]] = []
    descriptor = -1
    try:
        parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        parents.append(parent)
        for part in path.parts[1:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
            )
            parents.append(child)
            links.append((parent, part, child))
            parent = child
        for fd in parents:
            info = os.fstat(fd)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid not in {0, 1010}
                or info.st_mode & 0o022
            ):
                raise WebHeld("SBOX_WEB_TLS_CUSTODY")  # noqa: TRY301 -- All held ancestry retires while the primary refusal is retained.
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent
        )
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid not in {0, 1010}
            or info.st_nlink != 1
            or not 0 < info.st_size <= _MAX_CERT
            or info.st_mode & (0o077 if private else 0o022)
            or _identity(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
            != _identity(info)
        ):
            raise WebHeld("SBOX_WEB_TLS_CUSTODY")  # noqa: TRY301 -- Preserve the primary while closing the just-opened descriptor.
        for ancestor, name, child in links:
            if (
                _identity(os.stat(name, dir_fd=ancestor, follow_symlinks=False))[:5]
                != _identity(os.fstat(child))[:5]
            ):
                raise WebHeld("SBOX_WEB_TLS_CHANGED")  # noqa: TRY301 -- All held ancestry retires while the changed-input refusal is retained.
    except BaseException:
        _close_fds((descriptor, *reversed(parents)))
        raise
    else:
        try:
            _close_fds(tuple(reversed(parents)))
        except BaseException:
            _close_fds((descriptor,))
            raise
        return descriptor


def _public(descriptor: int) -> bytes:
    before = os.fstat(descriptor)
    data = os.pread(descriptor, _MAX_CERT + 1, 0)
    if len(data) != before.st_size or _identity(before) != _identity(os.fstat(descriptor)):
        raise WebHeld("SBOX_WEB_TLS_CHANGED")
    return data


def _client(tls: TlsFiles) -> tuple[ssl.SSLContext, str]:
    cert = ca = -1
    try:
        cert, ca = _held(tls.cert), _held(tls.ca)
        raw = _public(cert)
        end = raw.find(b"-----END CERTIFICATE-----")
        if end < 0:
            raise WebHeld("SBOX_WEB_TLS_CERTIFICATE")
        leaf = raw[: end + len(b"-----END CERTIFICATE-----")].decode("ascii")
        digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf)).hexdigest()
        ca_identity = _identity(os.fstat(ca))
        context = ssl.create_default_context(
            ssl.Purpose.SERVER_AUTH, cafile="/proc/self/fd/" + str(ca)
        )
        if _identity(os.fstat(ca)) != ca_identity:
            raise WebHeld("SBOX_WEB_TLS_CHANGED")
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.set_alpn_protocols(["http/1.1"])
        return context, digest
    finally:
        _close_fds((cert, ca))


class _AddressRow(ctypes.Structure):
    _fields_ = (
        ("next", ctypes.c_void_p),
        ("name", ctypes.c_void_p),
        ("flags", ctypes.c_uint),
        ("address", ctypes.c_void_p),
        ("netmask", ctypes.c_void_p),
        ("destination", ctypes.c_void_p),
        ("data", ctypes.c_void_p),
    )


def _assigned_address() -> None:
    """Read the native interface snapshot, including secondary IPv4 addresses; no DNS/bind."""
    library = ctypes.CDLL(None, use_errno=True)
    library.getifaddrs.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    library.getifaddrs.restype = ctypes.c_int
    library.freeifaddrs.argtypes = [ctypes.c_void_p]
    library.freeifaddrs.restype = None
    head = ctypes.c_void_p()
    if library.getifaddrs(ctypes.byref(head)) != 0:
        raise WebHeld("SBOX_WEB_ADDRESS_UNAVAILABLE")
    try:
        current = head.value
        while current is not None:
            row = _AddressRow.from_address(current)
            address = cast("int | None", row.address)
            if address is not None:
                family = int.from_bytes(ctypes.string_at(address, 2), sys.byteorder)
                if family == socket.AF_INET:
                    raw = ctypes.string_at(address, 16)
                    if socket.inet_ntoa(raw[4:8]) == ADDRESS[0]:
                        return
            current = cast("int | None", row.next)
    finally:
        library.freeifaddrs(head)
    raise WebHeld("SBOX_WEB_ADDRESS_UNAVAILABLE")


def _setup_handshake(client: ssl.SSLContext, server: ssl.SSLContext, digest: str) -> None:
    """Actual OpenSSL setup compatibility only; not a listening/native-service witness."""
    client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
    left = client.wrap_bio(client_in, client_out, server_hostname=ADDRESS[0])
    right = server.wrap_bio(server_in, server_out, server_side=True)
    complete = [False, False]
    total = 0
    while not all(complete):
        progressed = False
        for index, channel in enumerate((left, right)):
            if not complete[index]:
                try:
                    channel.do_handshake()
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                    pass
                else:
                    complete[index] = progressed = True
        for outgoing, incoming in ((client_out, server_in), (server_out, client_in)):
            data = outgoing.read()
            if data:
                total += len(data)
                if total > _MAX_CERT * 4:
                    raise WebHeld("SBOX_WEB_TLS_SETUP_LIMIT")
                incoming.write(data)
                progressed = True
        if not progressed:
            raise WebHeld("SBOX_WEB_TLS_SETUP_UNAVAILABLE")
    if (
        hashlib.sha256(left.getpeercert(binary_form=True) or b"").hexdigest() != digest
        or left.selected_alpn_protocol() != "http/1.1"
    ):
        raise WebHeld("SBOX_WEB_TLS_CERTIFICATE")


def validate_setup(tls: TlsFiles | None) -> None:
    """Read actual setup before slot tries/STATE/build; create no file, key, listener or lease."""
    if tls is None:
        raise WebHeld("SBOX_WEB_TLS_UNAVAILABLE")
    if tls != TlsFiles() or sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise WebHeld("SBOX_WEB_INPUTS")
    cert = key = -1
    try:
        # Original SI8/C-SB10: non-Root cannot take844 while sbweb is down.
        # Setup-only fact; actual non-Root bind acceptance is a separate OS test.
        if (
            int(Path("/proc/sys/net/ipv4/ip_unprivileged_port_start").read_text(encoding="ascii"))
            <= ADDRESS[1]
        ):
            raise WebHeld("SBOX_WEB_PORT_PRIVILEGE_UNAVAILABLE")  # noqa: TRY301 -- Setup owns one independent descriptor-retirement boundary.
        _assigned_address()
        client, digest = _client(tls)
        cert, key = _held(tls.cert), _held(tls.key, private=True)
        before = tuple(_identity(os.fstat(fd)) for fd in (cert, key))
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.minimum_version = ssl.TLSVersion.TLSv1_2
        server.load_cert_chain(f"/proc/self/fd/{cert}", f"/proc/self/fd/{key}")
        server.set_alpn_protocols(["http/1.1"])
        if before != tuple(_identity(os.fstat(fd)) for fd in (cert, key)):
            raise WebHeld("SBOX_WEB_TLS_CHANGED")  # noqa: TRY301 -- The already-open setup descriptors must all retire.
        _setup_handshake(client, server, digest)
    except WebHeld:
        raise
    except (OSError, ValueError):
        raise WebHeld("SBOX_WEB_TLS_UNAVAILABLE") from None
    finally:
        _close_fds((cert, key))


class _Probe:
    """One nonblocking real TLS/HTTP exchange; the caller owns the single deadline."""

    def __init__(self, context: ssl.SSLContext, digest: str) -> None:
        self.context, self.digest = context, digest
        self.sock: socket.socket | ssl.SSLSocket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setblocking(False)  # noqa: FBT003 -- Native socket method takes a positional flag.
        self.sent = 0
        self.answer = bytearray()
        self.version: str | None = None
        self.stage = "CONNECT"
        self.waiting_write = True
        self.request = (
            "GET " + HEALTH_PATH + " HTTP/1.1\r\nHost: 172.31.2.2:844\r\n"
            "Connection: close\r\nContent-Length: 0\r\n\r\n"
        ).encode("ascii")
        try:
            code = self.sock.connect_ex(ADDRESS)
            if code not in {0, errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY}:
                raise WebHeld("SBOX_WEB_TLS_CONNECT")  # noqa: TRY301 -- The one owned socket is closed on all failures.
        except BaseException:
            self.sock.close()
            raise

    def step(self) -> str | None:  # noqa: C901, PLR0911, PLR0912 -- One nonblocking four-stage TLS exchange retains its original single deadline.
        try:
            if self.stage == "CONNECT" and not self._connect():
                return None
            channel = self.sock
            if not isinstance(channel, ssl.SSLSocket):
                raise WebHeld("SBOX_WEB_TLS_UNAVAILABLE")
            if self.stage == "TLS":
                channel.do_handshake()
                if (
                    hashlib.sha256(channel.getpeercert(binary_form=True) or b"").hexdigest()
                    != self.digest
                    or channel.selected_alpn_protocol() != "http/1.1"
                ):
                    raise WebHeld("SBOX_WEB_TLS_CERTIFICATE")
                self.version = channel.version()
                if self.version is None:
                    raise WebHeld("SBOX_WEB_TLS_UNAVAILABLE")
                self.stage = "SEND"
            if self.stage == "SEND":
                self.sent += channel.send(self.request[self.sent :])
                self.waiting_write = True
                if self.sent != len(self.request):
                    return None
                self.stage = "READ"
                self.waiting_write = False
            data = channel.recv(min(4096, _MAX_HTTP + 1 - len(self.answer)))
            self.answer.extend(data)
            if len(self.answer) > _MAX_HTTP:
                raise WebHeld("SBOX_WEB_TLS_RESPONSE")
            if data:
                return None
            _response(bytes(self.answer))
            self.stage = "COMPLETE"
        except ssl.SSLWantReadError:
            self.waiting_write = False
            return None
        except ssl.SSLWantWriteError:
            self.waiting_write = True
            return None
        except BlockingIOError:
            self.waiting_write = self.stage != "READ"
            return None
        else:
            return self.version

    def close(self) -> None:
        self.sock.close()

    def _connect(self) -> bool:
        if not select.select([], [self.sock], [], 0)[1]:
            return False
        if self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
            raise WebHeld("SBOX_WEB_TLS_CONNECT")
        self.sock = self.context.wrap_socket(
            self.sock, server_hostname=ADDRESS[0], do_handshake_on_connect=False
        )
        self.stage = "TLS"
        return True


def _response(raw: bytes) -> None:
    head, separator, body = raw.partition(b"\r\n\r\n")
    rows = head.split(b"\r\n")
    headers = [row.partition(b":") for row in rows[1:]]
    if (
        not separator
        or rows[0] != b"HTTP/1.1 200 OK"
        or body != HEALTH_BODY
        or sum(name.lower() == b"content-length" for name, _, _ in headers) != 1
        or any(name.lower() in {b"set-cookie", b"transfer-encoding"} for name, _, _ in headers)
        or (b"content-length", b":", str(len(body)).encode())
        not in [(name.lower(), sep, value.strip()) for name, sep, value in headers]
    ):
        raise WebHeld("SBOX_WEB_TLS_RESPONSE")


def _interpreter(path: Path) -> None:
    shape = ("/", "data", "sb", "releases", "sv", "venv", "bin", "python")
    if (
        path.parts[:4] != shape[:4]
        or len(path.parts) != len(shape)
        or path.parts[-3:] != shape[-3:]
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", path.parts[4]) is None
    ):
        raise WebHeld("SBOX_WEB_INTERPRETER")
    for parent in (*reversed(path.parent.parents), path.parent):
        info = parent.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or parent.resolve(strict=True) != parent
        ):
            raise WebHeld("SBOX_WEB_INTERPRETER")
    program = path.lstat()
    if (
        not stat.S_ISREG(program.st_mode)
        or program.st_uid != 0
        or stat.S_IMODE(program.st_mode) != _PROGRAM_MODE
        or program.st_nlink != 1
    ):
        raise WebHeld("SBOX_WEB_INTERPRETER")


def _seccomp_architecture() -> str:
    architecture = os.uname().machine
    if architecture not in {"aarch64", "x86_64"}:
        raise WebHeld("SBOX_WEB_SECCOMP_ARCHITECTURE")
    return architecture


class WebOwner:
    """A second original Root-owned group under the Root slot owner's existing loop."""

    def __init__(
        self,
        kernel: Kernel,
        deadline_ns: int,
        group: _Group,
        listener: socket.socket,
        probe: _Probe,
    ) -> None:
        self.kernel, self.deadline, self.group = kernel, deadline_ns, group
        self.listener, self.exchange = listener, probe
        self.child: _Child | None = None
        self.last = kernel.NativeClock.mono_ns()
        self.observation: WebObservation | None = None

    @classmethod
    def start(
        cls,
        k: Kernel,
        interpreter: Path,
        *,
        deadline_ns: int,
        tls: TlsFiles | None,
        retain: Callable[[WebOwner], None] | None = None,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> WebOwner:
        if tls is None:
            raise WebHeld("SBOX_WEB_TLS_UNAVAILABLE")
        if retain is None:
            raise WebHeld("SBOX_WEB_OWNER_UNAVAILABLE")
        if tls != TlsFiles() or sys.platform != "linux" or os.getresuid() != (0, 0, 0):
            raise WebHeld("SBOX_WEB_INPUTS")
        architecture = _seccomp_architecture()
        now = k.NativeClock.mono_ns()
        if type(deadline_ns) is not int or deadline_ns <= now:
            raise WebHeld("SBOX_WEB_START_DEADLINE")
        _interpreter(interpreter)
        context, digest = _client(tls)
        key = _held(tls.key, private=True)
        os.close(key)
        if cancelled():
            raise WebHeld("SBOX_WEB_CANCELLED")
        if k.NativeClock.mono_ns() >= deadline_ns:
            raise WebHeld("SBOX_WEB_START_DEADLINE")
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        owner = None
        try:
            listener.bind(ADDRESS)
            listener.listen(32)
            listener.setblocking(False)  # noqa: FBT003 -- Native socket method takes a positional flag.
            owner = cls(k, deadline_ns, k._HelperGroup(), listener, _Probe(context, digest))
            retain(owner)  # The original Activation holds this resource before a partial fork.
            if cancelled():
                raise WebHeld("SBOX_WEB_CANCELLED")  # noqa: TRY301 -- Retire the retained listener/probe before this actual birth refusal propagates.
            if k.NativeClock.mono_ns() >= deadline_ns:
                raise WebHeld("SBOX_WEB_START_DEADLINE")  # noqa: TRY301 -- The same absolute budget still owns cleanup of the retained resources.
            owner.child = k._fork_exec(
                (
                    "/usr/bin/setpriv",
                    "--no-new-privs",
                    f"--seccomp-filter=/usr/local/lib/trader-vps/seccomp/svc-{architecture}.bpf",
                    "--",
                    str(interpreter),
                    "-I",
                    "-B",
                    str(MODULE),
                    "--child",
                ),
                Path("/"),
                _ENV,
                listener.fileno(),
                track_pidfd=True,
                helper_group=owner.group,
            )
        except BaseException:
            if owner is None:
                listener.close()
            else:
                owner.close(deadline_ns)
            raise
        else:
            return owner

    @property
    def fds(self) -> tuple[int, ...]:
        return tuple(
            fd
            for fd in (
                None if self.child is None else self.child.log_fd,
                self.group.pidfd,
                self.exchange.sock.fileno(),
            )
            if fd is not None and fd >= 0
        )

    def _native(self) -> bool:
        child, group = self.child, self.group
        if child is None or group.pid != child.pid or group.pidfd is None or group.start is None:
            raise WebHeld("SBOX_WEB_CHILD_OWNER")
        if group.observe_terminal() or select.select([group.pidfd], [], [], 0)[0]:
            raise WebHeld("SBOX_WEB_CHILD_EXITED")
        before = self.kernel._proc_group_record(child.pid)
        if not group.bound:
            if before[1:3] != (child.pid, child.pid):
                return False
            group.bind()
        before = self.kernel._proc_group_record(child.pid)
        descriptor = os.open(
            f"/proc/{child.pid}/status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            raw = os.read(descriptor, _MAX_CERT + 1)
            if len(raw) > _MAX_CERT or os.read(descriptor, 1):
                raise WebHeld("SBOX_WEB_CHILD_IDENTITY")
        finally:
            _close_fds((descriptor,))
        if before != self.kernel._proc_group_record(child.pid) or before != (
            os.getpid(),
            child.pid,
            child.pid,
            group.start,
        ):
            raise WebHeld("SBOX_WEB_CHILD_IDENTITY")
        fields = dict(
            line.split(":", 1) for line in raw.decode("ascii").splitlines() if ":" in line
        )
        uids = tuple(map(int, fields["Uid"].split()))
        if uids == (0, 0, 0, 0):
            return False  # The exact owned wrapper has not completed its one credential drop.
        if (
            uids != (_UID,) * 4
            or tuple(map(int, fields["Gid"].split())) != (_UID,) * 4
            or fields["Groups"].split()
            or fields["NoNewPrivs"].strip() != "1"
            or any(int(fields[name], 16) for name in _CAP_FIELDS)
        ):
            raise WebHeld("SBOX_WEB_CHILD_IDENTITY")
        return True

    def tick(self, now_ns: int) -> WebObservation | None:
        # Root may reuse its loop snapshot after start() did real IO. Read fresh
        # native time here; normal elapsed Root work is not clock rollback.
        sampled = self.kernel.NativeClock.mono_ns()
        if sampled < self.last:
            raise WebHeld("SBOX_WEB_CLOCK_ROLLBACK")
        now_ns = sampled
        self.last = now_ns
        if not self._native():
            if now_ns >= self.deadline:
                raise WebHeld("SBOX_WEB_START_DEADLINE")
            return None
        if self.child is not None:
            with suppress(BlockingIOError):
                os.read(
                    self.child.log_fd, _MAX_CERT
                )  # Bounded discard; child bytes never become Root diagnostics.
        if self.observation is not None:
            return self.observation
        if now_ns >= self.deadline:
            raise WebHeld("SBOX_WEB_START_DEADLINE")
        version = self.exchange.step()
        if version is None:
            return None
        if self.child is None or self.group.start is None or not self._native():
            raise WebHeld("SBOX_WEB_CHILD_IDENTITY")
        measured = self.kernel.NativeClock.mono_ns()
        if measured < now_ns or measured >= self.deadline:
            raise WebHeld("SBOX_WEB_START_DEADLINE")
        self.observation = WebObservation(
            self.child.pid,
            self.group.start,
            (_UID,) * 4,
            self.exchange.digest,
            version,
            ADDRESS,
            measured,
        )
        return self.observation

    def probe(self, now_ns: int) -> WebObservation | None:
        return self.tick(now_ns)

    def close(self, deadline_ns: int) -> None:
        primary = sys.exception()
        errors: list[BaseException] = []
        reaped = False
        try:
            if self.group.pid is not None:
                self.kernel._sbox_group_reap(
                    self.group, self.child, deadline_ns, self.kernel.NativeClock.mono_ns()
                )
            reaped = True
        except BaseException as error:  # noqa: BLE001 -- Every independent owned retirement is attempted.
            errors.append(error)
        for owned_resource in (self.exchange, self.listener):
            try:
                owned_resource.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve the first refusal and cleanup debt.
                errors.append(error)
        if reaped and self.child is not None:
            child, self.child = self.child, None
            for fd in (child.log_fd, child.pid_fd):
                if fd is not None:
                    try:
                        os.close(fd)
                    except BaseException as error:  # noqa: BLE001 -- Both native descriptors are independently attempted.
                        errors.append(error)
        if errors:
            debt = BaseExceptionGroup("SBOX_WEB_RETIREMENT_UNCONFIRMED", errors)
            if primary is not None:
                raise primary from debt
            raise debt


def _drop() -> None:
    library = ctypes.CDLL(None, use_errno=True)
    last = int(Path("/proc/sys/kernel/cap_last_cap").read_text(encoding="ascii"))
    if not 0 <= last < _CAPACITY:
        raise WebHeld("SBOX_WEB_CREDENTIALS")
    for cap in range(last + 1):
        if library.prctl(23, cap, 0, 0, 0) and library.prctl(24, cap, 0, 0, 0):
            raise WebHeld("SBOX_WEB_CREDENTIALS")
    if library.prctl(47, 4, 0, 0, 0) or library.prctl(38, 1, 0, 0, 0):
        raise WebHeld("SBOX_WEB_CREDENTIALS")
    os.setgroups([])
    os.setresgid(_UID, _UID, _UID)
    os.setresuid(_UID, _UID, _UID)
    header = (ctypes.c_uint32 * 2)(0x20080522, 0)
    data = (ctypes.c_uint32 * 6)()
    if library.capset(ctypes.byref(header), ctypes.byref(data)) or library.prctl(4, 0, 0, 0, 0):
        raise WebHeld("SBOX_WEB_CREDENTIALS")
    if os.getresuid() != (_UID,) * 3 or os.getresgid() != (_UID,) * 3 or os.getgroups():
        raise WebHeld("SBOX_WEB_CREDENTIALS")


def _health_page() -> type[Page]:
    from trader_safebox.approve.web import Page, Response  # noqa: PLC0415 -- Only the selected isolated SafeBox child imports its own package.

    class RootHealthPage(Page):
        def allows(self, peer_ip: str) -> bool:
            return peer_ip == ADDRESS[0] or super().allows(peer_ip)

        async def handle(self, request: HttpRequest) -> Response:
            if request.peer_ip == ADDRESS[0]:
                if (
                    request.method == "GET"
                    and request.path == HEALTH_PATH
                    and not request.query
                    and not request.body
                    and request.headers.get("host") == "172.31.2.2:844"
                    and not any(name in request.headers for name in ("cookie", "origin"))
                ):
                    return Response(200, HEALTH_BODY)
                return Response(403)
            if request.path == HEALTH_PATH:
                return Response(404)
            return await super().handle(request)

    return RootHealthPage


def _child() -> int:
    if sys.platform != "linux" or os.getresuid() != (0, 0, 0):
        raise WebHeld("SBOX_WEB_CHILD_ROOT")
    from trader_safebox.process_guard import guard_process  # noqa: PLC0415 -- Apply the original post-exec guard in the selected SafeBox interpreter before TLS custody.

    guard_process()
    from trader_safebox.approve import web  # noqa: PLC0415 -- The selected isolated SafeBox interpreter supplies the original module.

    inherited = socket.socket(fileno=3)
    if inherited.getsockname() != ADDRESS or not inherited.getsockopt(
        socket.SOL_SOCKET, socket.SO_ACCEPTCONN
    ):
        raise WebHeld("SBOX_WEB_LISTENER")
    os.dup2(inherited.fileno(), 4, inheritable=False)
    inherited.close()
    listener = socket.socket(fileno=4)
    cert = key = -1
    try:
        cert, key = _held(TlsFiles().cert), _held(TlsFiles().key, private=True)
        before = (os.fstat(cert), os.fstat(key))
        context = web.server_context(Path(f"/proc/self/fd/{cert}"), Path(f"/proc/self/fd/{key}"))
        if any(
            _identity(prior) != _identity(os.fstat(fd))
            for prior, fd in zip(before, (cert, key), strict=True)
        ):
            raise WebHeld("SBOX_WEB_TLS_CHANGED")
    finally:
        _close_fds((cert, key))
    _drop()
    resource.setrlimit(resource.RLIMIT_DATA, (64 * 1024 * 1024, 64 * 1024 * 1024))
    web.prepare_process()
    page = _health_page()(web.SboxLink(web.unix_connector(web.WEB_SOCK)), web.Config())
    asyncio.run(web._serve(web.SbwebServer(page, context), listener))
    return 0


def _main() -> int:
    if sys.argv[1:] != ["--child"]:
        raise WebHeld("SBOX_WEB_ARGUMENTS")
    return _child()


if __name__ == "__main__":
    try:
        code = _main()
    except BaseException:  # noqa: BLE001 -- A fixed native child must never render private paths, exceptions or key material.
        sys.stderr.write("SBOX_WEB_CHILD_REFUSED\n")
        raise SystemExit(78) from None
    raise SystemExit(code)
