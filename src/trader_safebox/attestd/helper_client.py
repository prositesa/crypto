"""SafeBox's independent IMAGE v1 transport; no IMAGE/product imports or trust flags.

Only the fixed root-owned helper endpoint is used. SO_PEERCRED uid0 is checked
BEFORE any request byte is sent. R/three directional pipes and P/one actual PTY
master are validated independently here. EOF never substitutes for the bounded
versioned cleanup receipt. Unknown/failed cleanup latches this client HELD.
"""

from __future__ import annotations

import asyncio
import fcntl
import hashlib
import json
import os
import re
import socket
import stat
import struct
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_safebox.attestd.protocol import MAX_CALL_BYTES, BoundCall, encode_call
from trader_safebox.attestd.render import RenderedPrompt, render_prompt
from trader_safebox.attestd.spawn_profile import SCHEMALESS_KIND_NAMES, LaunchProfile

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader_safebox.attestd.execution import AccountBinding, AccountBindingPort
    from trader_safebox.vault.clock import Clock

HELPER_SOCKET: Final = Path("/run/brain/helper.sock")
_ATTESTD_GID: Final = 1120
_SOCKET_MODE: Final = 0o660
_RECEIPT_CAP: Final = 1024
_RIGHTS_CAP: Final = 64
_PIPE_COUNT: Final = 3
_MAX_WAIT_STATUS: Final = 65535
_MAX_SIGNAL: Final = 64
_STATUS_BYTE: Final = 0xFF
_MAX_NS: Final = 2**63 - 1
_MAX_TIMEOUT_MS: Final = 300000
_MILLISECONDS: Final = 1_000_000
_NANOSECONDS: Final = 1_000_000_000
_TIOCGPTN: Final = 0x80045430
_UCRED: Final = struct.Struct("3i")
_LENGTH: Final = struct.Struct("!I")
_INTEGER: Final = struct.Struct("i")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_CALL_ID: Final = re.compile(r"cal_[0-9A-HJKMNP-TV-Z]{26}")
_CONTEXT_SHA: Final = re.compile(r"[0-9a-f]{64}")
_REASONS: Final = frozenset(
    {"EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"}
)
_REFUSALS: Final = frozenset(
    {"NOT_SIGNED_IN", "ACCOUNT_METADATA_REFUSED", "PROFILE_HELD", "FAILED"}
)
_FAILURES: Final = frozenset({"EXECUTION_FAILED", "CLEANUP_FAILED"})


class HelperError(ValueError):
    """Fixed data-free transport/protocol refusal; never echoes CLI/input bytes."""


class HelperHeldError(HelperError):
    """The trusted helper or actual confirmed cleanup is unavailable."""


class HelperRefusalError(HelperError):
    def __init__(self, code: str, cleanup: str) -> None:
        super().__init__("IMAGE refused the launch")
        self.code, self.cleanup = code, cleanup


class HelperFailureError(HelperError):
    def __init__(
        self, code: str, cleanup: str, wait_status: int | None, peak_rss_bytes: int
    ) -> None:
        super().__init__("IMAGE execution or cleanup failed")
        self.code, self.cleanup = code, cleanup
        self.wait_status, self.peak_rss_bytes = wait_status, peak_rss_bytes


class HandoffKind(StrEnum):
    CALL = "CALL"
    PTY = "PTY"


@dataclass(frozen=True, slots=True)
class TerminalReceipt:
    reason: str
    wait_status: int
    peak_rss_bytes: int
    exit_code: int | None
    signal: int | None


def now(clock: Clock) -> int:
    value = clock.monotonic_ns()
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise HelperError("invalid SafeBox monotonic clock")
    return value


def _timeout(value: int) -> int:
    if type(value) is not int or not 0 < value <= _MAX_TIMEOUT_MS:
        raise HelperError("invalid finite helper timeout")
    return value


async def _ready(
    connection: socket.socket, deadline: int, clock: Clock, *, writing: bool = False
) -> None:
    remaining = deadline - now(clock)
    if remaining <= 0:
        raise HelperError("IMAGE transport deadline")
    loop = asyncio.get_running_loop()
    future: asyncio.Future[None] = loop.create_future()

    def available() -> None:
        if not future.done():
            future.set_result(None)

    descriptor = connection.fileno()
    add = loop.add_writer if writing else loop.add_reader
    remove = loop.remove_writer if writing else loop.remove_reader
    add(descriptor, available)
    try:
        async with asyncio.timeout(remaining / _NANOSECONDS):
            await future
    except TimeoutError:
        raise HelperError("IMAGE transport deadline") from None
    finally:
        remove(descriptor)


def _close(descriptors: tuple[int, ...] | list[int]) -> None:
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            continue


def _rights(ancillary: list[tuple[int, int, bytes]]) -> list[int]:
    result: list[int] = []
    for level, kind, data in ancillary:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            aligned = data[: len(data) - len(data) % _INTEGER.size]
            result.extend(item[0] for item in _INTEGER.iter_unpack(aligned))
    return result


async def _message(
    connection: socket.socket, count: int, deadline: int, clock: Clock
) -> tuple[bytes, list[tuple[int, int, bytes]], int]:
    while True:
        if now(clock) >= deadline:
            raise HelperError("IMAGE transport deadline")
        try:
            payload, ancillary, flags, _ = connection.recvmsg(
                count, socket.CMSG_SPACE(_RIGHTS_CAP), socket.MSG_CMSG_CLOEXEC
            )
        except BlockingIOError:
            await _ready(connection, deadline, clock)
            continue
        return payload, ancillary, flags


async def _read_exact(connection: socket.socket, size: int, deadline: int, clock: Clock) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        payload, ancillary, flags = await _message(connection, remaining, deadline, clock)
        _close(_rights(ancillary))
        if not payload or ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
            raise HelperError("IMAGE receipt transport refused")
        chunks.append(payload)
        remaining -= len(payload)
    return b"".join(chunks)


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise HelperError("duplicate IMAGE receipt field")
    return result


def _constant(value: str) -> object:
    del value
    raise HelperError("invalid IMAGE receipt number")


async def _frame(connection: socket.socket, deadline: int, clock: Clock) -> dict[str, object]:
    size = _LENGTH.unpack(await _read_exact(connection, _LENGTH.size, deadline, clock))[0]
    if not 0 < size <= _RECEIPT_CAP:
        raise HelperError("invalid IMAGE receipt bound")
    try:
        value = json.loads(
            (await _read_exact(connection, size, deadline, clock)).decode("ascii"),
            object_pairs_hook=_pairs,
            parse_constant=_constant,
        )
    except (ValueError, UnicodeError, RecursionError):
        raise HelperError("invalid IMAGE receipt JSON") from None
    if type(value) is not dict:
        raise HelperError("invalid IMAGE receipt object")
    return value


def _header(value: dict[str, object], kind: str, fields: set[str]) -> str:
    if (
        set(value) != fields
        or value["type"] != kind
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise HelperError("invalid IMAGE v1 receipt")
    cleanup = value["cleanup"]
    if type(cleanup) is not str or cleanup not in {"COMPLETE", "FAILED"}:
        raise HelperError("invalid IMAGE cleanup outcome")
    return cleanup


def _wait_status(value: object) -> tuple[int, int | None, int | None]:
    if type(value) is not int or not 0 <= value <= _MAX_WAIT_STATUS:
        raise HelperError("invalid raw waitpid status")
    if os.WIFEXITED(value):
        return value, os.WEXITSTATUS(value), None
    if os.WIFSIGNALED(value) and value <= _STATUS_BYTE and 1 <= os.WTERMSIG(value) <= _MAX_SIGNAL:
        return value, None, os.WTERMSIG(value)
    raise HelperError("waitpid status is not a terminal process end")


def _rss(value: object) -> int:
    if type(value) is not int or not 0 <= value <= _MAX_NS:
        raise HelperError("invalid IMAGE RSS observation")
    return value


def _refusal(value: dict[str, object]) -> HelperRefusalError:
    cleanup = _header(value, "helper.refusal", {"type", "version", "code", "cleanup"})
    code = value["code"]
    if type(code) is not str or code not in _REFUSALS or (cleanup == "FAILED" and code != "FAILED"):
        raise HelperError("invalid IMAGE refusal code")
    return HelperRefusalError(code, cleanup)


def decode_terminal(value: dict[str, object]) -> TerminalReceipt:
    """Closed v1 receipt validation; no EOF, guessed code or waitpid-to-exit shortcut."""
    if value.get("type") == "helper.failure":
        cleanup = _header(
            value,
            "helper.failure",
            {"type", "version", "code", "cleanup", "wait_status", "peak_rss_bytes"},
        )
        code = value["code"]
        if (
            type(code) is not str
            or code not in _FAILURES
            or (code == "CLEANUP_FAILED") != (cleanup == "FAILED")
        ):
            raise HelperError("invalid IMAGE failure outcome")
        status = None if value["wait_status"] is None else _wait_status(value["wait_status"])[0]
        raise HelperFailureError(code, cleanup, status, _rss(value["peak_rss_bytes"]))
    cleanup = _header(
        value,
        "helper.exit",
        {"type", "version", "reason", "wait_status", "peak_rss_bytes", "cleanup"},
    )
    reason = value["reason"]
    if cleanup != "COMPLETE" or type(reason) is not str or reason not in _REASONS:
        raise HelperError("invalid IMAGE terminal outcome")
    status, exit_code, signum = _wait_status(value["wait_status"])
    return TerminalReceipt(reason, status, _rss(value["peak_rss_bytes"]), exit_code, signum)


def _pipes(descriptors: list[int]) -> None:
    if len(descriptors) != _PIPE_COUNT or len(set(descriptors)) != _PIPE_COUNT:
        raise HelperError("three distinct IMAGE pipes required")
    identities: set[tuple[int, int]] = set()
    for descriptor, mode in zip(descriptors, (os.O_WRONLY, os.O_RDONLY, os.O_RDONLY), strict=True):
        details = os.fstat(descriptor)
        identities.add((details.st_dev, details.st_ino))
        if (
            not stat.S_ISFIFO(details.st_mode)
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != mode
        ):
            raise HelperError("invalid IMAGE pipe direction or type")
        _inherit(descriptor, enabled=False)
    if len(identities) != _PIPE_COUNT:
        raise HelperError("duplicate IMAGE pipe identity")


def _pty(descriptors: list[int]) -> None:
    if len(descriptors) != 1:
        raise HelperError("one IMAGE PTY required")
    descriptor = descriptors[0]
    if not stat.S_ISCHR(os.fstat(descriptor).st_mode) or not os.isatty(descriptor):
        raise HelperError("IMAGE PTY master required")
    fcntl.ioctl(descriptor, _TIOCGPTN, struct.pack("I", 0))
    _inherit(descriptor, enabled=False)


def _inherit(descriptor: int, *, enabled: bool) -> None:
    os.set_inheritable(descriptor, enabled)


async def receive_handoff(
    connection: socket.socket, kind: HandoffKind, *, deadline: int, clock: Clock
) -> tuple[int, ...]:
    """Independent receiver; production caller has already authenticated root."""
    payload, ancillary, flags = await _message(connection, 1, deadline, clock)
    descriptors = _rights(ancillary)
    try:
        if payload == b"F":
            if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC):
                raise HelperError("IMAGE refusal cannot transfer descriptors")  # noqa: TRY301 - close all received FDs.
            raise _refusal(await _frame(connection, deadline, clock))  # noqa: TRY301
        expected = b"R" if kind is HandoffKind.CALL else b"P"
        if (
            type(kind) is not HandoffKind
            or payload != expected
            or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
            or len(ancillary) != 1
            or ancillary[0][:2] != (socket.SOL_SOCKET, socket.SCM_RIGHTS)
            or len(ancillary[0][2]) != len(descriptors) * _INTEGER.size
        ):
            raise HelperError("invalid IMAGE descriptor handoff")  # noqa: TRY301
        (_pipes if kind is HandoffKind.CALL else _pty)(descriptors)
        return tuple(descriptors)
    except BaseException:
        _close(descriptors)
        raise


def _endpoint() -> os.stat_result:
    for parent in reversed(HELPER_SOCKET.parents):
        details = parent.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
            raise HelperHeldError("IMAGE endpoint ancestor custody refused")
    details = HELPER_SOCKET.lstat()
    if (
        not stat.S_ISSOCK(details.st_mode)
        or details.st_uid != 0
        or details.st_gid != _ATTESTD_GID
        or details.st_nlink != 1
        or stat.S_IMODE(details.st_mode) != _SOCKET_MODE
    ):
        raise HelperHeldError("IMAGE endpoint custody refused")
    return details


def authenticate_root(connection: socket.socket) -> None:
    if connection.family != socket.AF_UNIX or connection.type != socket.SOCK_STREAM:
        raise HelperHeldError("local IMAGE stream required")
    pid, uid, _ = _UCRED.unpack(
        connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)
    )
    if uid != 0 or pid <= 0:
        raise HelperHeldError("IMAGE root peer required")


def validate_account_binding(
    binding: AccountBinding | None, profile: LaunchProfile, *, call: BoundCall | None = None
) -> dict[str, object]:
    from trader_safebox.attestd.execution import AccountBinding  # noqa: PLC0415 -- independent adapter cycle; actual type checked at use.

    if type(profile) is not LaunchProfile or type(binding) is not AccountBinding:
        raise HelperHeldError("authenticated account context unavailable")
    profile.require_ready()
    if (
        type(binding.account_id) is not str
        or _ACCOUNT.fullmatch(binding.account_id) is None
        or type(binding.provider) is not str
        or binding.provider != profile.provider
        or type(binding.cli_uid) is not int
        or binding.cli_uid != profile.cli_uid
        or type(binding.home) is not str
        or binding.home
        != f"/home/ai/{profile.provider.removesuffix('_cli')}/accounts/{binding.account_id}/home"
        or type(binding.context_ref) is not str
        or type(binding.context_sha256) is not str
        or _CONTEXT_SHA.fullmatch(binding.context_sha256) is None
    ):
        raise HelperHeldError("authenticated account context refused")
    expected = f"login/{profile.provider}.json"
    if call is not None:
        if (
            type(call) is not BoundCall
            or call.profile != profile
            or _CALL_ID.fullmatch(call.request.call_id) is None
            or call.request.kind.value in {"STATUS", "VERSION"}
        ):
            raise HelperHeldError("account call context refused")
        digest = hashlib.sha256(encode_call(call.request)).hexdigest()
        expected = f"calls/{call.request.call_id}.{digest}.json"
    if binding.context_ref != expected:
        raise HelperHeldError("account context reference refused")
    return {
        "helper_version": 2,
        "account_id": binding.account_id,
        "context_ref": binding.context_ref,
        "context_sha256": binding.context_sha256,
    }


def _request(
    call: BoundCall, rendered: RenderedPrompt | None, binding: AccountBinding | None = None
) -> bytes:
    if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
        raise HelperError("invalid bound helper call")
    encode_call(call.request)
    profile, request = call.profile, call.request
    profile.check_model(request.model)
    if request.kind.value == "STATUS":
        raise HelperHeldError("uncorrelated account status unavailable")
    context = (
        {}
        if request.kind.value == "VERSION"
        else validate_account_binding(binding, profile, call=call)
    )
    if request.kind.value == "VERSION" and binding is not None:
        raise HelperError("installation version cannot carry account context")
    system = prompt = schema = schema_id = ""
    if request.kind.value in SCHEMALESS_KIND_NAMES:
        profile.frozen_command(request.kind.value)
        if rendered is not None:
            raise HelperError("frozen helper command cannot carry a prompt")
    else:
        if type(rendered) is not RenderedPrompt:
            raise HelperError("rendered charter input required")
        if render_prompt(call, rendered.charter_core.decode("utf-8")) != rendered:
            raise HelperError("helper input differs from this call rendering")
        system, prompt = rendered.system.decode("utf-8"), rendered.prompt.decode("utf-8")
        schema = "" if rendered.schema is None else rendered.schema.decode("ascii")
        schema_id = request.body.schema_id or ""
    return _encode(
        {
            "helper_mode": "CALL",
            "provider": profile.provider,
            "kind": request.kind.value,
            "model": request.model,
            "system": system,
            "prompt": prompt,
            "schema_id": schema_id,
            "schema": schema,
            **context,
        }
    )


def _encode(value: dict[str, object]) -> bytes:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(data) <= MAX_CALL_BYTES:
        raise HelperError("IMAGE request exceeds its bound")
    return data


class HelperSession:
    """Own control+handoff descriptors; terminal read is single-owner and cancellation-safe."""

    def __init__(
        self,
        client: HelperClient,
        connection: socket.socket,
        descriptors: tuple[int, ...],
        duration_ms: int,
    ) -> None:
        self.client, self.connection = client, connection
        self._owned = descriptors
        self._deadline = (
            now(client.clock) + (duration_ms + client.cleanup_timeout_ms) * _MILLISECONDS
        )
        self._waiter: asyncio.Task[TerminalReceipt] | None = None
        self._complete = False
        self._cancel_sent = False

    def take_descriptors(self) -> tuple[int, ...]:
        if not self._owned:
            raise HelperError("IMAGE descriptors already transferred")
        result, self._owned = self._owned, ()
        return result

    async def _terminal(self) -> TerminalReceipt:
        try:
            result = decode_terminal(
                await _frame(self.connection, self._deadline, self.client.clock)
            )
        except HelperFailureError as error:
            self._complete = error.cleanup == "COMPLETE"
            if not self._complete:
                self.client.hold()
            raise
        except BaseException:
            self.client.hold()
            raise
        else:
            self._complete = True
            return result

    async def wait(self) -> TerminalReceipt:
        if self._waiter is None:
            self._waiter = asyncio.create_task(self._terminal())
        return await asyncio.shield(self._waiter)

    async def cancel_and_wait(self) -> TerminalReceipt:
        try:
            async with asyncio.timeout(self.client.cleanup_timeout_ms / 1000):
                if not self._complete and not self._cancel_sent:
                    self._cancel_sent = True
                    await asyncio.get_running_loop().sock_sendall(self.connection, b"C")
                return await self.wait()
        except HelperFailureError:
            raise
        except BaseException:  # noqa: BLE001 - cancellation cannot imply completed cleanup.
            self.client.hold()
            raise HelperHeldError("IMAGE cleanup unconfirmed") from None

    async def close(self) -> None:
        try:
            try:
                await self.cancel_and_wait()
            except HelperFailureError as error:
                if error.cleanup != "COMPLETE":
                    raise
        finally:
            _close(self._owned)
            self._owned = ()
            self.connection.close()
            if self._waiter is not None and not self._waiter.done():
                self._waiter.cancel()
                await asyncio.gather(self._waiter, return_exceptions=True)


class HelperClient:
    """Trusted composition supplies finite timeouts and the EXISTING SafeBox clock."""

    def __init__(self, clock: Clock, *, frame_timeout_ms: int, cleanup_timeout_ms: int) -> None:
        self.clock = clock
        self.frame_timeout_ms = _timeout(frame_timeout_ms)
        self.cleanup_timeout_ms = _timeout(cleanup_timeout_ms)
        self._held = False
        now(clock)

    def hold(self) -> None:
        self._held = True

    async def _connect(self, deadline: int) -> socket.socket:
        if sys.platform != "linux" or self._held:
            raise HelperHeldError("IMAGE transport held")
        try:
            before = _endpoint()
        except OSError:
            raise HelperHeldError("IMAGE endpoint unavailable") from None
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(0.0)
        try:
            async with asyncio.timeout(max(0, deadline - now(self.clock)) / _NANOSECONDS):
                await asyncio.get_running_loop().sock_connect(connection, str(HELPER_SOCKET))
            authenticate_root(connection)  # MUST precede any request write.
            after = _endpoint()
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise HelperHeldError("IMAGE endpoint changed during connect")  # noqa: TRY301 - close owned socket.
        except BaseException:
            connection.close()
            raise
        else:
            return connection

    async def _grant(
        self,
        data: bytes,
        kind: HandoffKind,
        duration_ms: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> HelperSession:
        deadline = now(self.clock) + self.frame_timeout_ms * _MILLISECONDS
        connection = await self._connect(deadline)
        descriptors: tuple[int, ...] = ()
        try:
            async with asyncio.timeout(self.frame_timeout_ms / 1000):
                if revalidate is not None:
                    await revalidate()
                if now(self.clock) >= deadline:
                    raise HelperHeldError("IMAGE context validation deadline")  # noqa: TRY301 -- close owned connection.
                await asyncio.get_running_loop().sock_sendall(
                    connection, _LENGTH.pack(len(data)) + data
                )
                descriptors = await receive_handoff(
                    connection, kind, deadline=deadline, clock=self.clock
                )
            return HelperSession(self, connection, descriptors, duration_ms)
        except HelperRefusalError as error:
            if error.cleanup != "COMPLETE":
                self.hold()
            connection.close()
            raise
        except BaseException:
            _close(descriptors)
            self.hold()
            connection.close()  # root independently treats disconnect as cancel+cleanup.
            raise

    async def _start(
        self,
        data: bytes,
        kind: HandoffKind,
        duration_ms: int,
        revalidate: Callable[[], Awaitable[None]] | None = None,
    ) -> HelperSession:
        if self._held:
            raise HelperHeldError("IMAGE transport held")
        pending = asyncio.create_task(
            self._grant(data, kind, duration_ms)
            if revalidate is None
            else self._grant(data, kind, duration_ms, revalidate)
        )
        try:
            return await asyncio.shield(pending)
        except asyncio.CancelledError:
            cleanup = asyncio.create_task(self._abandon_start(pending))
            try:
                await asyncio.shield(cleanup)
            except BaseException:  # noqa: BLE001 - repeated cancellation leaves authority held.
                self.hold()
                raise HelperHeldError("IMAGE start cleanup unconfirmed") from None
            raise

    async def _abandon_start(self, pending: asyncio.Task[HelperSession]) -> None:
        try:
            async with asyncio.timeout((self.frame_timeout_ms + self.cleanup_timeout_ms) / 1000):
                session = await asyncio.shield(pending)
                await session.close()
        except HelperRefusalError as error:
            if error.cleanup != "COMPLETE":
                self.hold()
                raise
        except BaseException:
            self.hold()
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            raise

    async def start_call(
        self,
        call: BoundCall,
        rendered: RenderedPrompt | None,
        binding: AccountBinding | None = None,
        *,
        accounts: AccountBindingPort | None = None,
    ) -> HelperSession:
        data = _request(call, rendered, binding)
        duration = call.profile.outer_timeout_ms
        if duration is None:
            raise HelperHeldError("CLI outer timeout absent")
        if call.request.kind.value == "VERSION":
            return await self._start(data, HandoffKind.CALL, duration)
        if accounts is None:
            raise HelperHeldError("authenticated account owner unavailable")

        async def revalidate() -> None:
            if (
                await accounts.for_call(call) != binding
                or _request(call, rendered, binding) != data
            ):
                raise HelperHeldError("account call context changed before send")

        return await self._start(data, HandoffKind.CALL, duration, revalidate)

    async def start_login(
        self,
        profile: LaunchProfile,
        binding: AccountBinding | None = None,
        *,
        accounts: AccountBindingPort | None = None,
    ) -> HelperSession:
        if type(profile) is not LaunchProfile:
            raise HelperError("invalid login profile")
        profile.require_ready()
        row = profile.login
        if row is None or not row.url_hosts or not row.argv:
            raise HelperHeldError("captured frozen login command unavailable")
        row.__post_init__()
        context = validate_account_binding(binding, profile)
        if accounts is None or binding is None:
            raise HelperHeldError("authenticated account owner unavailable")
        data = _encode({"helper_mode": "LOGIN", "provider": profile.provider, **context})

        async def revalidate() -> None:
            current = await accounts.bind(profile, binding.account_id)
            profile.require_ready()
            row.__post_init__()
            if current != binding or validate_account_binding(binding, profile) != context:
                raise HelperHeldError("account login context changed before send")

        return await self._start(data, HandoffKind.PTY, row.ttl_ms, revalidate)
