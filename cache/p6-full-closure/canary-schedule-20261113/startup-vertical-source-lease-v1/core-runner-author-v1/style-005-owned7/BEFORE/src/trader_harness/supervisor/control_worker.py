"""B6/R7 sign-in relay on the existing authenticated InvocationSession.

The production transport authenticates the actual attestd uid1120 BEFORE bytes.
Core and attestd mint different session identifiers; only one live pairing is
held. A terminal R7 VERIFYING never becomes DONE_OK, identity or STATUS evidence.
No account/HOME owner, credential reader, model selector or canary is invented.
Correlated STATUS uses the existing paired ABI; official LOGOUT remains HELD.
SignOut revokes only matching local account work and never claims credential logout.
Injected transports are unit composition, never native authentication evidence.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, cast, runtime_checkable
from urllib.parse import urlsplit

from pydantic import TypeAdapter

from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import MAX_INT64, AccountId
from trader_domain.brain_specs import ProviderSpec, paste_code_accepted
from trader_domain.brain_wire import (
    AccountCheck,
    AccountOperationCancelV1,
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    DeviceCode,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInCancel,
    SignInCode,
    SignInEvent,
    SignInStart,
    SignInState,
    SignInUrl,
    SignOut,
)
from trader_harness.supervisor import attest_client
from trader_harness.supervisor.account_control import AccountOperationClient, AccountStatusClient
from trader_harness.supervisor.invocation import InvocationSession, InvocationSessionError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    type _LookupCall = Callable[
        [AccountOperationLookupControlV1], Awaitable[AccountOperationLookupReportV1]
    ]


_ENDPOINT: Final = "/run/brain/attestd.sock"
_HEADER: Final = 4
MAX_SIGNIN_BYTES: Final = 8 * 1024
_MS: Final = 1000
_IDENTIFIER: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_CODE: Final = re.compile(r"[\x21-\x7e]{8,2048}")
_ACCOUNT: Final = TypeAdapter(AccountId)
_URL: Final = TypeAdapter(SignInUrl)
_DEVICE: Final = TypeAdapter(DeviceCode)
_FIELDS: Final = frozenset(
    {"type", "version", "session_id", "state", "url", "needs_paste", "user_code", "reason"}
)
_TERMINAL: Final = frozenset(
    {SignInState.VERIFYING, SignInState.FAILED, SignInState.EXPIRED, SignInState.CANCELLED}
)


class ControlWorkerError(RuntimeError):
    """Closed diagnostic; never raw terminal text, code, URL or native errors."""


class RelayReason(StrEnum):
    PROFILE_HELD = "PROFILE_HELD"
    BUSY = "BUSY"
    PASSWORD_PROMPT_REFUSED = "PASSWORD_PROMPT_REFUSED"  # noqa: S105 - closed R7 reason.
    URL_HOST_REFUSED = "URL_HOST_REFUSED"
    TOKEN_SHAPED_REFUSED = "TOKEN_SHAPED_REFUSED"  # noqa: S105 - closed R7 reason.
    UNEXPECTED_PROMPT = "UNEXPECTED_PROMPT"
    ATTEMPTS_EXHAUSTED = "ATTEMPTS_EXHAUSTED"
    TTL = "TTL"
    IDLE = "IDLE"
    CANCELLED = "CANCELLED"
    CLI_ERROR = "CLI_ERROR"
    CLEANUP_REFUSED = "CLEANUP_REFUSED"


def _identifier(value: object) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise ControlWorkerError("signin_identifier_refused")
    return value


def _seconds(value: int) -> float:
    if type(value) is not int or not 0 < value <= MAX_INT64:
        raise ControlWorkerError("signin_finite_budget_required")
    return value / _MS


def _boolean(value: object) -> bool:
    return type(value) is bool


@dataclass(frozen=True, slots=True)
class RelayEvent:
    """Pure R7 DATA only; decoding does not authenticate a sender or HOME."""

    session_id: str
    state: SignInState
    url: str | None = field(default=None, repr=False)
    needs_paste: bool = False
    user_code: str | None = field(default=None, repr=False)
    reason: RelayReason | None = None

    def __post_init__(self) -> None:
        _identifier(self.session_id)
        if (
            type(self.state) is not SignInState
            or self.state is SignInState.DONE_OK
            or not _boolean(self.needs_paste)
            or (self.reason is not None and type(self.reason) is not RelayReason)
        ):
            raise ControlWorkerError("signin_event_refused")
        try:
            if self.url is not None:
                _URL.validate_python(self.url, strict=True)
                if "@" in urlsplit(self.url).netloc:
                    # R7 mirrors SafeBox check_login_url's USERINFO refusal.
                    raise ControlWorkerError("signin_event_refused")
            if self.user_code is not None:
                _DEVICE.validate_python(self.user_code, strict=True)
        except ValueError:
            raise ControlWorkerError("signin_event_refused") from None
        if self.state is SignInState.WAITING_USER:
            if self.url is None or not (self.needs_paste or self.user_code is not None):
                raise ControlWorkerError("signin_challenge_refused")
        elif self.url is not None or self.needs_paste or self.user_code is not None:
            raise ControlWorkerError("signin_challenge_refused")
        if self.state is SignInState.FAILED and self.reason is None:
            raise ControlWorkerError("signin_failure_reason_required")


def _canonical(value: dict[str, object]) -> bytes:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )
    if not 0 < len(data) <= MAX_SIGNIN_BYTES:
        raise ControlWorkerError("signin_frame_refused")
    return data


def encode_start(account_id: str) -> bytes:
    """Only the authenticated Core label; no requirement to be already signed in."""
    try:
        _ACCOUNT.validate_python(account_id, strict=True)
    except ValueError:
        raise ControlWorkerError("signin_account_refused") from None
    return _canonical({"type": "signin.start", "account_id": account_id})


def encode_code(session_id: str, code: str) -> bytes:
    if type(code) is not str or _CODE.fullmatch(code) is None:
        raise ControlWorkerError("signin_code_refused")
    return _canonical({"type": "signin.code", "session_id": _identifier(session_id), "code": code})


def encode_cancel(session_id: str) -> bytes:
    return _canonical({"type": "signin.cancel", "session_id": _identifier(session_id)})


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for name, item in items:
        if name in value:
            raise ControlWorkerError("signin_duplicate_field")
        value[name] = item
    return value


def _no_number(_value: str) -> object:
    raise ControlWorkerError("signin_number_refused")


def _event_bytes(event: RelayEvent) -> bytes:
    event.__post_init__()
    return _canonical(
        {
            "type": "signin.event",
            "version": "1",
            "session_id": event.session_id,
            "state": event.state.value,
            "url": event.url,
            "needs_paste": event.needs_paste,
            "user_code": event.user_code,
            "reason": None if event.reason is None else event.reason.value,
        }
    )


def decode_relay(data: bytes) -> RelayEvent:
    """Strict independent R7 v1 mirror; never peer or account authentication."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_SIGNIN_BYTES:
        raise ControlWorkerError("signin_frame_refused")
    try:
        value: object = json.loads(
            data.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_int=_no_number,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
        if type(value) is not dict or set(value) != _FIELDS:
            raise ControlWorkerError("signin_fields_refused")
        if value["type"] != "signin.event" or value["version"] != "1":
            raise ControlWorkerError("signin_version_refused")
        event = RelayEvent(
            _identifier(value["session_id"]),
            SignInState(value["state"]),
            cast("str | None", value["url"]),
            cast("bool", value["needs_paste"]),
            cast("str | None", value["user_code"]),
            None if value["reason"] is None else RelayReason(value["reason"]),
        )
        if _event_bytes(event) != data:
            raise ControlWorkerError("signin_noncanonical_frame")
    except (ValueError, TypeError, RecursionError):
        raise ControlWorkerError("signin_frame_refused") from None
    else:
        return event


class SignInConnection(Protocol):
    @property
    def session_id(self) -> str: ...
    async def receive(self) -> RelayEvent: ...
    async def code(self, code: str) -> None: ...
    async def cancel(self) -> RelayEvent: ...
    async def aclose(self) -> None: ...


class StatusTransport(Protocol):
    async def check(self, check: AccountStatusCheckV1) -> AccountStatusReportV1: ...


@runtime_checkable
class CurrentStatusTransport(Protocol):
    """Composition/test transport seam, never kernel or native cleanup authority."""

    async def check_current(self, check: AccountStatusCheckV2) -> AccountStatusReportV2: ...


class AccountOperationTransport(Protocol):
    async def execute(self, request: AccountOperationRequestV1) -> AccountOperationReportV1: ...
    async def cancel(self, operation_id: str) -> None: ...


class SignInTransport(Protocol):
    async def start(self, account_id: str) -> SignInConnection: ...


async def _read(reader: asyncio.StreamReader, seconds: float) -> bytes:
    # Human interaction can be idle. Only a started frame has a frame deadline;
    # start/command exchanges additionally have their outer finite deadline.
    first = await reader.read(1)
    if not first:
        raise ControlWorkerError("signin_terminal_event_required")
    async with asyncio.timeout(seconds):
        header = first + await reader.readexactly(_HEADER - 1)
        length = int.from_bytes(header, "big")
        if not 0 < length <= MAX_SIGNIN_BYTES:
            raise ControlWorkerError("signin_frame_length_refused")
        return await reader.readexactly(length)


async def _send(writer: asyncio.StreamWriter, payload: bytes) -> None:
    writer.write(len(payload).to_bytes(_HEADER, "big") + payload)
    await writer.drain()


class AttestSignInClient:
    """Actual fixed-endpoint uid1120 IO; no CLI/provider work is run here."""

    def __init__(
        self, provider: ProviderId, *, frame_timeout_ms: int, cancel_timeout_ms: int
    ) -> None:
        if type(provider) is not ProviderId or provider not in UID_OF:
            raise ControlWorkerError("signin_provider_refused")
        self._uid = UID_OF[provider] + 30
        self._frame_s, self._cancel_s = _seconds(frame_timeout_ms), _seconds(cancel_timeout_ms)

    async def _open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, tuple[int, ...]]:
        if os.geteuid() != self._uid:
            raise ControlWorkerError("signin_native_runner_uid_required")
        reader, writer = await asyncio.open_unix_connection(_ENDPOINT)
        try:
            peer = attest_client._peer_stamp(writer)  # noqa: SLF001 - same-package native uid1120 owner.
        except (ValueError, OSError, RuntimeError):
            await attest_client._close_writer(writer, self._cancel_s)  # noqa: SLF001 - existing bounded owner.
            raise ControlWorkerError("signin_native_peer_refused") from None
        else:
            return reader, writer, peer

    async def start(self, account_id: str) -> SignInConnection:
        payload = encode_start(account_id)
        writer: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(self._frame_s):
                reader, writer, peer = await self._open()
                await _send(writer, payload)
                first = decode_relay(await _read(reader, self._frame_s))
                if (
                    first.state is not SignInState.STARTING
                    or attest_client._peer_stamp(writer) != peer  # noqa: SLF001 - same native connection.
                ):
                    raise ControlWorkerError("signin_start_event_required")  # noqa: TRY301 - refuse within this writer's ownership fence.
                return _Connection(self, reader, writer, peer, first)
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            if writer is not None:
                await attest_client._close_writer(writer, self._cancel_s)  # noqa: SLF001 - bounded owner.
            raise ControlWorkerError("signin_start_unavailable") from None
        except BaseException:
            # Until return transfers this writer to _Connection, every unwind
            # owns its bounded close/abort. This is not a helper cleanup receipt.
            if writer is not None:
                await attest_client._close_writer(writer, self._cancel_s)  # noqa: SLF001 - bounded owner.
            raise

    async def _command(
        self, payload: bytes, session_id: str, owner_peer: tuple[int, ...]
    ) -> RelayEvent:
        writer: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(self._cancel_s):
                reader, writer, peer = await self._open()
                if peer[:3] != owner_peer[:3]:
                    raise ControlWorkerError("signin_server_process_changed")
                await _send(writer, payload)
                payload = b""  # Drop the transient paste buffer after drain; never log/store it.
                event = decode_relay(await _read(reader, self._frame_s))
                if (
                    event.session_id != session_id
                    or attest_client._peer_stamp(writer) != peer  # noqa: SLF001 - same native connection.
                    or await reader.read(1) != b""
                ):
                    raise ControlWorkerError("signin_command_reply_refused")
                return event
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise ControlWorkerError("signin_command_unavailable") from None
        finally:
            payload = b""
            if writer is not None:
                await attest_client._close_writer(writer, self._cancel_s)  # noqa: SLF001 - bounded owner.


class _Connection:
    def __init__(
        self,
        client: AttestSignInClient,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        peer: tuple[int, ...],
        first: RelayEvent,
    ) -> None:
        self._client, self._reader, self._writer, self._peer = client, reader, writer, peer
        self._first: RelayEvent | None = first
        self._id = first.session_id
        self._terminal: RelayEvent | None = None

    @property
    def session_id(self) -> str:
        return self._id

    async def receive(self) -> RelayEvent:
        if self._first is not None:
            result, self._first = self._first, None
            return result
        if self._terminal is not None:
            raise ControlWorkerError("signin_stream_already_terminal")
        try:
            result = decode_relay(await _read(self._reader, self._client._frame_s))  # noqa: SLF001 - same-module owned client.
            if (
                result.session_id != self._id
                or attest_client._peer_stamp(self._writer) != self._peer  # noqa: SLF001 - native same-stream guard.
            ):
                raise ControlWorkerError("signin_stream_binding_refused")
            if result.state in _TERMINAL:
                async with asyncio.timeout(self._client._frame_s):  # noqa: SLF001 - same-module owned client.
                    if await self._reader.read(1) != b"":
                        raise ControlWorkerError("signin_terminal_has_extra_bytes")
                self._terminal = result
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise ControlWorkerError("signin_stream_unavailable") from None
        else:
            return result

    async def code(self, code: str) -> None:
        event = await self._client._command(encode_code(self._id, code), self._id, self._peer)  # noqa: SLF001 - same-module owned client.
        if event.state is not SignInState.CODE_SUBMITTED:
            raise ControlWorkerError("signin_code_ack_refused")

    async def cancel(self) -> RelayEvent:
        if self._terminal is not None:
            return self._terminal
        try:
            event = await self._client._command(encode_cancel(self._id), self._id, self._peer)  # noqa: SLF001 - same-module owned client.
        except ControlWorkerError:
            terminal = self._completed()
            if terminal is not None:
                return terminal
            raise
        if event.state not in _TERMINAL:
            raise ControlWorkerError("signin_terminal_cleanup_required")
        return event

    def _completed(self) -> RelayEvent | None:
        # receive() may complete in the other task while a control socket awaits.
        return self._terminal

    async def aclose(self) -> None:
        # Connection closure alone never claims helper cleanup; the worker must
        # first receive a genuine terminal event/command acknowledgement.
        await attest_client._close_writer(self._writer, self._client._cancel_s)  # noqa: SLF001 - bounded native owner.


@dataclass(slots=True)
class _Pair:
    core_id: str
    account_id: str
    opening: asyncio.Task[SignInConnection]
    stream: SignInConnection | None = None
    event: asyncio.Task[RelayEvent] | None = None
    last: RelayEvent | None = None
    closing: asyncio.Task[None] | None = None
    code_pending: bool = False
    status: asyncio.Task[AccountStatusReportV1] | None = None
    status_used: bool = False
    status_check: AccountStatusCheckV1 | None = None
    status_report: AccountStatusReportV1 | None = None
    status_report_sent: bool = False


@dataclass(slots=True)
class _AccountOperation:
    request: AccountOperationRequestV1
    task: asyncio.Task[AccountOperationReportV1]
    report: AccountOperationReportV1 | None = None


@dataclass(slots=True)
class _AccountLookup:
    control: AccountOperationLookupControlV1
    task: asyncio.Task[AccountOperationLookupReportV1]
    report: AccountOperationLookupReportV1 | None = None


@dataclass(slots=True)
class _CurrentStatus:
    check: AccountStatusCheckV2
    task: asyncio.Task[AccountStatusReportV2]
    report: AccountStatusReportV2 | None = None
    sent: bool = False


class ControlWorker:
    """One session's sign-in consumer; the existing session remains the sole pump."""

    def __init__(
        self,
        session: InvocationSession,
        spec: ProviderSpec,
        *,
        frame_timeout_ms: int,
        cancel_timeout_ms: int,
        transport: SignInTransport | None = None,
        status_transport: StatusTransport | None = None,
        operation_transport: AccountOperationTransport | None = None,
    ) -> None:
        if type(session) is not InvocationSession or type(spec) is not ProviderSpec:
            raise ControlWorkerError("native_control_session_required")
        # One validated same-package snapshot, originating in actual startup and
        # its native HELLO. It is not an account, HOME or authentication flag.
        hello = RunnerHello.model_validate_json(session._hello.model_dump_json(warnings="error"))  # noqa: SLF001 - explicit existing session provenance.
        source = session._scope.spec  # noqa: SLF001 - same immutable startup snapshot, no new session ABI.
        expected = (spec.provider, spec.version_pin, spec.tree_sha256)
        if expected != (hello.provider_id, hello.cli_version, hello.tree_sha256) or expected != (
            source.provider,
            source.version_pin,
            source.tree_sha256,
        ):
            raise ControlWorkerError("control_installation_binding_refused")
        self._session, self._spec = session, replace(spec)
        self._cancel_s = _seconds(cancel_timeout_ms)
        self._frame_s = _seconds(frame_timeout_ms)
        self._transport = (
            transport
            if transport is not None
            else AttestSignInClient(
                hello.provider_id,
                frame_timeout_ms=frame_timeout_ms,
                cancel_timeout_ms=cancel_timeout_ms,
            )
        )
        self._status_transport = (
            status_transport
            if status_transport is not None
            else AccountStatusClient(
                hello,
                self._spec,
                session._clock,  # noqa: SLF001 - same actual authenticated session Clock.
                frame_timeout_ms=frame_timeout_ms,
                cancel_timeout_ms=cancel_timeout_ms,
            )
        )
        self._operation_transport = (
            operation_transport
            if operation_transport is not None
            else AccountOperationClient(
                hello,
                self._spec,
                session._clock,  # noqa: SLF001 - Same owned InvocationSession Clock.
                frame_timeout_ms=frame_timeout_ms,
                cancel_timeout_ms=cancel_timeout_ms,
            )
        )
        self._current_status_transport: CurrentStatusTransport | None = None
        if isinstance(self._status_transport, CurrentStatusTransport):
            self._current_status_transport = self._status_transport
        self._current_status: _CurrentStatus | None = None
        self._current_seen: set[str] = set()
        self._operation_start_nonce = hello.start_nonce
        self._operation: _AccountOperation | None = None
        self._operation_debt = False
        self._lookup: _AccountLookup | None = None
        self._status_debt = False
        self._pair: _Pair | None = None
        self._next: asyncio.Task[LinkFrame] | None = None
        self._seen: set[str] = set()
        self._stop = asyncio.Event()
        self._runner: asyncio.Task[None] | None = None
        self._shutdown_task: asyncio.Task[None] | None = None
        self._started = self._closed = False
        self.last_refusal: str | None = None

    async def run(self) -> None:  # noqa: PLR0912 - Single existing pump arbitrates received controls before all outcomes.
        if self._started or self._closed:
            raise ControlWorkerError("control_worker_already_used")
        self._started = True
        self._runner = asyncio.current_task()
        self._next = asyncio.create_task(self._session.next_control())
        stop = asyncio.create_task(self._stop.wait())
        primary: BaseException | None = None
        try:
            await self._run_controls(stop)
        except InvocationSessionError:
            primary = ControlWorkerError("core_control_session_closed")
            raise primary from None
        except BaseException as error:
            primary = error
            raise
        finally:
            stop.cancel()
            try:
                await asyncio.gather(stop, return_exceptions=True)
            finally:
                try:
                    await self.aclose()
                except BaseException as secondary:
                    if primary is None:
                        raise
                    primary.add_note(
                        "CURRENT_STATUS_RUN_CLOSE_SECONDARY:" + type(secondary).__name__
                    )

    async def _run_controls(self, stop: asyncio.Task[bool]) -> None:
        while True:
            if self._next is None:
                raise ControlWorkerError("core_control_session_closed")
            tasks: set[asyncio.Task[object]] = {self._next, stop}
            pair = self._pair
            if pair is not None:
                if pair.stream is None:
                    tasks.add(pair.opening)
                elif pair.event is not None:
                    tasks.add(pair.event)
            if pair is not None and pair.status is not None:
                tasks.add(pair.status)
            current = self._current_status
            if current is not None and not current.task.done():
                tasks.add(current.task)
            if self._operation is not None and not self._operation.task.done():
                tasks.add(self._operation.task)
            elif self._operation is not None and not self._control_ready():
                await self._advance_operation()
            await self._lookup_wait(tasks)
            done, _pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if stop in done:
                return
            if self._next in done:
                frame = self._next.result()
                self._next = None
                try:
                    await self._dispatch(frame)
                finally:
                    del frame
                    done.clear()  # Do not retain a completed task carrying a pasted code.
                    tasks.clear()
                self._next = asyncio.create_task(self._session.next_control())
            await self._advance_operation()
            await self._advance_lookup()
            await self._advance_current_status()
            await self._advance()
            done.clear()
            tasks.clear()

    def request_stop(self) -> None:
        """Wake the consumer without cancelling a pending R7 start or reader."""
        self._stop.set()

    async def shutdown(self) -> None:
        """One shielded composition owner; an uncertain close never becomes clean.

        Standalone aclose() retains its existing diagnostic/debt semantics. The
        production composition additionally retires local transports/tasks after
        failure, while preserving the unconfirmed helper-cleanup diagnostic.
        """
        self.request_stop()
        if self._shutdown_task is None:
            self._shutdown_task = asyncio.create_task(self._shutdown_owned())
        await asyncio.shield(self._shutdown_task)

    async def _shutdown_owned(self) -> None:
        uncertain = False
        runner = self._runner
        if runner is not None and runner is not asyncio.current_task():
            done, _ = await asyncio.wait({runner}, timeout=self._cancel_s)
            if not done:
                uncertain = True
                # Cooperative stop did not finish. Cancel only the consumer;
                # its finally still owns the shielded genuine R7 cleanup.
                runner.cancel()
                done, _ = await asyncio.wait({runner}, timeout=self._cancel_s)
                if not done:
                    uncertain = True
        try:
            await self.aclose()
        except (OSError, ValueError, RuntimeError, TimeoutError):
            uncertain = True
        if self._pair is not None:
            uncertain = True
            self.last_refusal = "signin_cleanup_unconfirmed"
            await self._retire_failed_pair(self._pair)
        if self._next is not None:
            if not await self._retire_task(self._next, self._cancel_s):
                uncertain = True
            self._next = None
        if (
            runner is not None
            and runner is not asyncio.current_task()
            and not await self._retire_task(runner, self._cancel_s)
        ):
            uncertain = True
        if uncertain:
            self.last_refusal = "signin_cleanup_unconfirmed"
            raise ControlWorkerError("signin_cleanup_unconfirmed")

    async def _retire_task(self, task: asyncio.Task[object], seconds: float) -> bool:
        if not task.done():
            done, _ = await asyncio.wait({task}, timeout=seconds)
            if not done:
                # Failure-only local abandonment, never a clean R7 receipt.
                task.cancel()
                done, _ = await asyncio.wait({task}, timeout=self._cancel_s)
                if not done:
                    return False
        if not task.cancelled():
            task.exception()  # Consume failure without echoing foreign details.
        return True

    async def _retire_failed_pair(self, pair: _Pair) -> None:
        """Close owned IO as UNCONFIRMED so readers can observe real EOF.

        A transport close/abort says nothing about the helper's process group.
        That debt remains in last_refusal and the retained pair even after all
        local tasks settle. No account replacement or model retry is performed.
        """
        settled = await self._retire_task(pair.opening, self._frame_s + self._cancel_s)
        if pair.status is not None and not await self._retire_task(pair.status, self._cancel_s):
            settled = False
        stream = pair.stream
        if (
            stream is None
            and pair.opening.done()
            and not pair.opening.cancelled()
            and pair.opening.exception() is None
        ):
            stream = pair.opening.result()
            pair.stream = stream
        if stream is not None:
            try:
                async with asyncio.timeout(self._cancel_s):
                    await stream.aclose()
            except (OSError, ValueError, RuntimeError, TimeoutError):
                settled = False
        for task in (pair.event, pair.closing):
            if task is not None and not await self._retire_task(task, self._cancel_s):
                settled = False
        if not settled:
            raise ControlWorkerError("signin_cleanup_unconfirmed")

    async def _dispatch(self, frame: LinkFrame) -> None:  # noqa: C901, PLR0912 - Closed legacy plus correlated operation ABI.
        if type(frame) is not LinkFrame:
            raise ControlWorkerError("native_core_control_required")
        try:
            frame.__post_init__()
            body = type(frame.body).model_validate_json(
                frame.body.model_dump_json(warnings="error")
            )
        except (ValueError, TypeError):
            raise ControlWorkerError("core_control_refused") from None
        if frame.verb is LinkVerb.SIGNIN_START and type(body) is SignInStart:
            if (
                self._operation is not None
                or self._operation_debt
                or self._current_status is not None
            ):
                self.last_refusal = "account_operation_busy_or_unconfirmed"
                return
            if self._status_debt:
                self.last_refusal = "status_cleanup_unconfirmed"
                return
            if self._pair is not None or body.session_id in self._seen:
                raise ControlWorkerError("signin_session_busy_or_replayed")
            self._seen.add(body.session_id)
            self._pair = _Pair(
                body.session_id,
                body.account_id,
                asyncio.create_task(self._transport.start(body.account_id)),
            )
        elif frame.verb is LinkVerb.SIGNIN_CODE and type(body) is SignInCode:
            pair = self._owned(body.session_id)
            if (
                pair.stream is None
                or pair.last is None
                or pair.last.state is not SignInState.WAITING_USER
                or not pair.last.needs_paste
                or pair.code_pending
                or not paste_code_accepted(self._spec, body.code)
            ):
                raise ControlWorkerError("signin_code_not_expected")
            pair.code_pending = True
            await pair.stream.code(body.code)
        elif frame.verb is LinkVerb.SIGNOUT and isinstance(body, AccountOperationLookupControlV1):
            self._lookup_control(body)
        elif frame.verb is LinkVerb.SIGNOUT and isinstance(
            body, (AccountOperationRequestV1, AccountOperationCancelV1)
        ):
            await self._operation_control(body)
        elif frame.verb in {LinkVerb.ACCOUNT_CHECK, LinkVerb.SIGNOUT}:
            await self._account_control(frame.verb, body)
        elif frame.verb is LinkVerb.SIGNIN_CANCEL and type(body) is SignInCancel:
            if body.session_id in self._seen and (
                self._pair is None or self._pair.core_id != body.session_id
            ):
                # A terminal R7 event can cross an already-sent Core cancel.
                # It must never cancel a subsequent account's live session.
                self.last_refusal = "signin_retired_cancel_ignored"
                return
            await self._retire_status(self._owned(body.session_id))
            await self._close_pair()
        else:
            # No existing Core failure frame for account.check/signout exists.
            # A status or successful sign-out must never be fabricated for them.
            raise ControlWorkerError("unsupported_core_control_abi")

    async def _lookup_wait(self, tasks: set[asyncio.Task[object]]) -> None:
        if self._lookup is not None and not self._lookup.task.done():
            tasks.add(self._lookup.task)
        elif self._lookup is not None and not self._control_ready():
            await self._advance_lookup()

    def _lookup_control(self, control: AccountOperationLookupControlV1) -> None:
        if (
            control.provider_id != self._spec.provider
            or control.session_start_nonce != self._operation_start_nonce
            or self._lookup is not None
            or self._current_status is not None
            or self._stop.is_set()
        ):
            self.last_refusal = "account_metadata_session_or_busy_refused"
            return
        lookup = getattr(self._operation_transport, "lookup_metadata", None)
        if not callable(lookup):
            self.last_refusal = "account_metadata_transport_unavailable"
            return
        operation = cast(
            "_LookupCall",
            lookup,
        )

        async def run() -> AccountOperationLookupReportV1:
            return await operation(control)

        self._lookup = _AccountLookup(control, asyncio.create_task(run()))

    async def _advance_lookup(self) -> None:
        metadata = self._lookup
        if metadata is None or self._control_ready() or self._stop.is_set():
            return
        if metadata.report is None:
            if not metadata.task.done():
                return
            try:
                metadata.report = metadata.task.result()
            except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.CancelledError):
                self.last_refusal = "account_metadata_unconfirmed"
                self._lookup = None  # Only this completed metadata task is retired.
                return
        report = metadata.report
        if type(report) is not AccountOperationLookupReportV1:
            raise ControlWorkerError("account_metadata_report_refused")
        actual = report.model_dump(mode="json", warnings="error")
        expected = metadata.control.model_dump(mode="json", warnings="error")
        if any(actual.get(name) != value for name, value in expected.items() if name != "action"):
            raise ControlWorkerError("account_metadata_report_correlation_refused")
        if self._control_ready():
            return
        await self._session.send_control(LinkFrame(LinkVerb.STATUS_REPORT, report))
        if self._lookup is metadata:
            self._lookup = None

    async def _retire_lookup(self) -> None:
        metadata = self._lookup
        if metadata is None:
            return
        if not metadata.task.done():
            metadata.task.cancel()
        # Observe this exact task under existing transport cleanup allowance; never physical C.
        done, _ = await asyncio.wait((metadata.task,), timeout=self._cancel_s)
        if metadata.task not in done:
            self.last_refusal = "account_metadata_cleanup_unconfirmed"
            raise ControlWorkerError("account_metadata_cleanup_unconfirmed")
        await asyncio.gather(metadata.task, return_exceptions=True)
        if self._lookup is metadata:
            self._lookup = None

    def _operation_cleanup_held(self) -> bool:
        return self._operation_debt or self._status_debt or self._current_status is not None

    async def _operation_control(
        self, body: AccountOperationRequestV1 | AccountOperationCancelV1
    ) -> None:
        if isinstance(body, AccountOperationCancelV1):
            operation = self._operation
            if operation is None:
                return
            expected = operation.request.model_dump(mode="json", warnings="error")
            cancel = body.model_dump(mode="json", warnings="error")
            if any(
                cancel.get(name) != value for name, value in expected.items() if name != "action"
            ):
                self.last_refusal = "account_operation_foreign_cancel"
                return
            await self._operation_transport.cancel(operation.request.operation_id)
            return
        if (
            body.provider_id != self._spec.provider
            or body.start_nonce != self._operation_start_nonce
            or self._operation is not None
            or self._operation_cleanup_held()
        ):
            self.last_refusal = "account_operation_busy_or_unconfirmed"
            return
        if self._pair is not None:
            if self._pair.account_id != body.account_id:
                self.last_refusal = "account_operation_foreign_signin_busy"
                return
            await self._retire_status(self._pair)
            await self._close_pair()
            if self._operation_cleanup_held():
                self.last_refusal = "account_operation_cleanup_unconfirmed"
                return
        request = body.model_copy(deep=True)
        self._operation = _AccountOperation(
            request, asyncio.create_task(self._operation_transport.execute(request))
        )

    async def _advance_operation(self) -> None:
        operation = self._operation
        if (
            operation is None
            or self._operation_debt
            or self._control_ready()
            or self._stop.is_set()
        ):
            return
        if operation.report is None:
            if not operation.task.done():
                return
            try:
                operation.report = operation.task.result()
            except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.CancelledError):
                self._operation_debt = True
                self.last_refusal = "account_operation_cleanup_unconfirmed"
                return
        report = operation.report
        if type(report) is not AccountOperationReportV1:
            self._operation_debt = True
            raise ControlWorkerError("account_operation_result_refused")
        expected = operation.request.model_dump(mode="json", warnings="error")
        actual = report.result.model_dump(mode="json", warnings="error")
        if any(
            actual.get(name) != expected[name]
            for name in expected.keys()
            - {
                "action",
                "account_operation_version",
                "boot_id",
                "time_namespace",
                "issued_mono_ns",
                "expires_mono_ns",
            }
        ):
            self._operation_debt = True
            raise ControlWorkerError("account_operation_result_correlation_refused")
        if self._control_ready():
            return
        await self._session.send_control(LinkFrame(LinkVerb.STATUS_REPORT, report))
        if self._operation is operation:
            self._operation = None  # Notification only; Core already owns terminal acceptance.

    async def _retire_operation(self) -> None:
        operation = self._operation
        if operation is None:
            return
        try:
            try:
                await self._operation_transport.cancel(operation.request.operation_id)
            finally:
                async with asyncio.timeout(self._cancel_s):
                    await asyncio.shield(operation.task)
        except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.CancelledError):
            self._operation_debt = True
            self.last_refusal = "account_operation_cleanup_unconfirmed"
            raise ControlWorkerError("account operation cleanup unconfirmed") from None
        else:
            self._operation = None

    async def _account_control(self, verb: LinkVerb, body: object) -> None:
        if verb is LinkVerb.ACCOUNT_CHECK and type(body) is AccountStatusCheckV2:
            self._begin_current_status(body)
        elif verb is LinkVerb.ACCOUNT_CHECK and type(body) is AccountStatusCheckV1:
            pair = self._pair
            if (
                pair is None
                or pair.core_id != body.session_id
                or pair.account_id != body.account_id
                or pair.last is None
                or pair.last.state is not SignInState.VERIFYING
                or pair.status_used
                or self._status_debt
            ):
                self.last_refusal = "status_operation_refused"
                return
            pair.status_used = True
            pair.status_check = body.model_copy(deep=True)
            pair.status = asyncio.create_task(self._status_transport.check(body))
        elif verb is LinkVerb.ACCOUNT_CHECK and type(body) is AccountCheck:
            # Legacy DATA has no operation/context binding. Never borrow a proof.
            self.last_refusal = "status_operation_required"
        elif verb is LinkVerb.SIGNOUT and type(body) is SignOut:
            # Core already revoked its local status/canary admission. Root has no
            # genuine LOGOUT context yet: no credential success/ack is invented.
            self.last_refusal = "logout_producer_held"
            if (
                self._current_status is not None
                and self._current_status.check.account_id == body.account_id
            ):
                await self._retire_current_status()
            if self._pair is not None and self._pair.account_id == body.account_id:
                await self._retire_status(self._pair)
                try:
                    await self._close_pair()
                except ControlWorkerError:
                    self.last_refusal = "logout_cleanup_unconfirmed"
                else:
                    self.last_refusal = "logout_producer_held"
        else:
            raise ControlWorkerError("account_control_body_refused")

    def _owned(self, core_id: str) -> _Pair:
        if self._pair is None or self._pair.core_id != core_id:
            raise ControlWorkerError("signin_core_correlation_refused")
        return self._pair

    def _check(self, pair: _Pair, event: RelayEvent) -> None:
        if type(event) is not RelayEvent or pair.stream is None:
            raise ControlWorkerError("native_relay_event_required")
        event.__post_init__()
        if event.session_id != pair.stream.session_id:
            raise ControlWorkerError("signin_attestd_correlation_refused")
        if event.url is not None and urlsplit(event.url).hostname not in self._spec.login_url_hosts:
            raise ControlWorkerError("signin_url_host_refused")

    async def _project(self, pair: _Pair, event: RelayEvent) -> None:
        self._check(pair, event)
        await self._session.send_control(
            LinkFrame(
                LinkVerb.SIGNIN_EVENT,
                SignInEvent(
                    session_id=pair.core_id,
                    provider_id=self._spec.provider,
                    account_id=pair.account_id,
                    state=event.state,
                    url=event.url,
                    user_code=event.user_code,
                    needs_paste=event.needs_paste,
                    expires_utc_ns=None,
                    reason=None if event.reason is None else event.reason.value,
                ),
            )
        )

    async def _retire_status(self, pair: _Pair) -> None:
        pair.status_report = None
        pair.status_report_sent = False
        task = pair.status
        if task is None:
            return
        # Clear ownership before any await: a late completion cannot publish.
        pair.status = None
        if not task.done():
            self._status_debt = True
            task.cancel()
        if not await self._retire_task(task, self._cancel_s):
            self._status_debt = True
            pair.status = task  # Retain uncertain local ownership; never forget a live task.
        if task.cancelled() or (task.done() and task.exception() is not None):
            self._status_debt = True
        if self._status_debt:
            self.last_refusal = "status_cleanup_unconfirmed"

    def _control_ready(self) -> bool:
        # A queued item can already be received while the awaiting _next task
        # has not resumed. The native inbox observation is read-only; neither
        # this method nor the observation consumes/reorders/authenticates DATA.
        return (self._next is not None and self._next.done()) or self._session.control_ready()

    def _completed_status(self, pair: _Pair) -> AccountStatusReportV1 | None:
        task = pair.status
        if task is not None:
            if not task.done():
                return None
            pair.status = None
            try:
                pair.status_report = task.result()
            except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.CancelledError):
                self._status_debt = True
                self.last_refusal = "status_cleanup_unconfirmed"
                return None
        return pair.status_report

    async def _advance_status(self, pair: _Pair) -> None:
        report = self._completed_status(pair)
        if report is None:
            return
        if self._pair is not pair or self._stop.is_set() or self._status_debt:
            return
        if (
            type(report) is not AccountStatusReportV1
            or pair.status_check is None
            or (report.cli_version, report.tree_sha256)
            != (self._spec.version_pin, self._spec.tree_sha256)
            or (report.operation_id, report.context_sha256)
            != (pair.status_check.operation_id, pair.status_check.context_sha256)
            or (report.session_id, report.account_id, report.provider_id)
            != (pair.core_id, pair.account_id, self._spec.provider)
        ):
            self._status_debt = True
            self.last_refusal = "status_result_refused"
            return
        if self._control_ready():
            return  # Retain report/task outcome until run dispatches received controls.
        if not pair.status_report_sent:
            await self._session.send_control(LinkFrame(LinkVerb.STATUS_REPORT, report))
            pair.status_report_sent = True
        if self._pair is not pair or self._stop.is_set() or self._control_ready():
            return  # Sending can await the link; never outrun an already received revoke.
        # Terminal decision linearizes here, with no await between the final inbox
        # observation and this decision. Later controls cannot unsend this decision; Core still
        # independently revalidates its own operation/current-account state.
        positive = report.signed_in is True and report.version_ok is True and report.reason is None
        await self._session.send_control(
            LinkFrame(
                LinkVerb.SIGNIN_EVENT,
                SignInEvent(
                    session_id=pair.core_id,
                    provider_id=self._spec.provider,
                    account_id=pair.account_id,
                    state=SignInState.DONE_OK if positive else SignInState.FAILED,
                    url=None,
                    user_code=None,
                    needs_paste=False,
                    expires_utc_ns=None,
                    reason=None if positive else "CLI_ERROR",
                ),
            )
        )
        self._pair = None

    async def _advance(self) -> None:
        pair = self._pair
        if pair is None:
            return
        try:
            await self._advance_status(pair)
            if self._pair is not pair:
                return
            if pair.stream is None and pair.opening.done():
                pair.stream = pair.opening.result()
                _identifier(pair.stream.session_id)
                pair.event = asyncio.create_task(pair.stream.receive())
            if pair.event is not None and pair.event.done():
                stream = pair.stream
                if stream is None:
                    raise ControlWorkerError("signin_stream_required")
                event = pair.event.result()
                pair.event = None
                self._check(pair, event)
                if event.state is SignInState.WAITING_USER and pair.code_pending:
                    # A waiting challenge queued before the command ACK is stale.
                    # Only the ordered start stream's CODE_SUBMITTED can retire
                    # this fence before a subsequent fresh WAITING_USER event.
                    pair.event = asyncio.create_task(stream.receive())
                    return
                if event.state is SignInState.CODE_SUBMITTED:
                    pair.code_pending = False
                await self._project(pair, event)
                pair.last = event
                if event.state in _TERMINAL:
                    if event.reason is RelayReason.CLEANUP_REFUSED:
                        raise ControlWorkerError("signin_cleanup_unconfirmed")
                    await stream.aclose()
                    if event.state is not SignInState.VERIFYING:
                        self._pair = None
                else:
                    pair.event = asyncio.create_task(stream.receive())
        except (OSError, ValueError, RuntimeError, TimeoutError):
            self.last_refusal = "signin_relay_unavailable"
            raise ControlWorkerError("signin_relay_unavailable") from None

    async def _cleanup(self, pair: _Pair) -> None:
        stream = pair.stream
        if stream is None:
            stream = await asyncio.shield(pair.opening)
            pair.stream = stream
        event = pair.last
        if (
            (event is None or event.state not in _TERMINAL)
            and pair.event is not None
            and pair.event.done()
            and not pair.event.cancelled()
        ):
            try:
                observed = pair.event.result()
                self._check(pair, observed)
                if observed.state in _TERMINAL:
                    event = observed
            except (OSError, ValueError, RuntimeError):
                pass
        if event is None or event.state not in _TERMINAL:
            event = await stream.cancel()
        self._check(pair, event)
        if event.state not in _TERMINAL or event.reason is RelayReason.CLEANUP_REFUSED:
            raise ControlWorkerError("signin_cleanup_unconfirmed")
        # Only a real terminal cleanup event/ACK permits stopping the start reader.
        if pair.event is not None:
            pair.event.cancel()
            await asyncio.gather(pair.event, return_exceptions=True)
        await stream.aclose()

    async def _close_pair(self) -> None:
        pair = self._pair
        if pair is None:
            return
        if pair.status is not None and not pair.status.done():
            raise ControlWorkerError("status_cleanup_unconfirmed")
        if pair.closing is None:
            pair.closing = asyncio.create_task(self._cleanup(pair))
        try:
            async with asyncio.timeout(self._cancel_s):
                await asyncio.shield(pair.closing)
        except (OSError, ValueError, RuntimeError, TimeoutError):
            # Retain the pair and its original cleanup task; no retry, forgotten
            # reader, fake cleanup receipt or replacement sign-in is permitted.
            self.last_refusal = "signin_cleanup_unconfirmed"
            raise ControlWorkerError("signin_cleanup_unconfirmed") from None
        self._pair = None

    async def aclose(self) -> None:
        primary: BaseException | None = None
        try:
            if self._closed:
                return
            try:
                await self._retire_lookup()
                await self._retire_operation()
            finally:
                try:
                    if self._pair is not None:
                        await self._retire_status(self._pair)
                    await self._close_pair()
                    if self._next is not None:
                        self._next.cancel()
                        await asyncio.gather(self._next, return_exceptions=True)
                        self._next = None
                    self._closed = self._lookup is None
                finally:
                    await self._session.aclose()
        except BaseException as error:
            primary = error
            raise
        finally:
            try:
                await self._retire_current_status()
            except BaseException as secondary:
                if primary is None:
                    raise
                primary.add_note("CURRENT_STATUS_CLOSE_SECONDARY:" + type(secondary).__name__)
            finally:
                if self._current_status is not None:
                    self._closed = False

    def _begin_current_status(self, check: AccountStatusCheckV2) -> None:
        if (
            self._stop.is_set()
            or self._closed
            or self._pair is not None
            or self._operation is not None
            or self._lookup is not None
            or self._operation_debt
            or self._status_debt
            or self._current_status is not None
            or check.operation_id in self._current_seen
            or self._current_status_transport is None
        ):
            self.last_refusal = "current_status_busy_or_unconfirmed"
            return
        native = AccountStatusCheckV2.model_validate(
            {name: getattr(check, name) for name in AccountStatusCheckV2.model_fields}, strict=True
        )
        # Reserve this actual operation before the owned task can run/await.
        self._current_seen.add(native.operation_id)
        self._current_status = _CurrentStatus(
            native, asyncio.create_task(self._current_status_transport.check_current(native))
        )

    def _current_report(self, row: _CurrentStatus) -> AccountStatusReportV2 | None:
        if row.report is None:
            if not row.task.done():
                return None
            try:
                report = row.task.result()
            except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.CancelledError):
                self._status_debt = True
                self.last_refusal = "current_status_cleanup_unconfirmed"
                return None
            if type(report) is not AccountStatusReportV2:
                self._status_debt = True
                raise ControlWorkerError("current_status_result_refused")
            row.report = AccountStatusReportV2.model_validate(
                {name: getattr(report, name) for name in AccountStatusReportV2.model_fields},
                strict=True,
            )
        report = row.report
        hello = self._session._hello  # noqa: SLF001 -- Original captured native session, not IPC-selected identity.
        if (
            (report.provider_id, report.account_id, report.operation_id, report.context_sha256)
            != (
                self._spec.provider,
                row.check.account_id,
                row.check.operation_id,
                row.check.context_sha256,
            )
            or (report.cli_version, report.tree_sha256)
            != (self._spec.version_pin, self._spec.tree_sha256)
            or hello.start_nonce != self._operation_start_nonce
        ):
            self._status_debt = True
            raise ControlWorkerError("current_status_result_correlation_refused")
        return report

    async def _advance_current_status(self) -> None:
        row = self._current_status
        if row is None or self._status_debt or self._stop.is_set() or self._control_ready():
            return
        report = self._current_report(row)
        if report is None:
            return
        if self._current_status is not row or self._control_ready() or self._stop.is_set():
            return
        if not row.sent:
            await self._session.send_control(LinkFrame(LinkVerb.STATUS_REPORT, report))
            row.sent = True
        if self._current_status is not row or self._control_ready() or self._stop.is_set():
            return
        # The native transport returns only after its actual terminal+EOF/cleanup.
        # Core independently accepts/denies this original operation's live receipt.
        self._current_status = None

    async def _retire_current_status(self) -> None:
        row = self._current_status
        if row is None:
            return
        if not row.task.done():
            self._status_debt = True
            row.task.cancel()
        if not await self._retire_task(row.task, self._cancel_s):
            self._status_debt = True
        if row.task.cancelled() or (row.task.done() and row.task.exception() is not None):
            self._status_debt = True
        if self._status_debt:
            self.last_refusal = "current_status_cleanup_unconfirmed"
            raise ControlWorkerError("current_status_cleanup_unconfirmed")
        self._current_report(row)
        if self._current_status is row:
            self._current_status = None
