"""SI6A peer/admission server component; actual execution and attestation are trusted ports.

This is attestd.sock, not sbox's attest.sock. Its body uses the existing CallRun 512KiB bound.
The listener must be bound by trusted composition. That composition must supply a finite
whole-frame timeout: no sbox timeout, call deadline, episode or role mapping is guessed here.
No CLI, account file, release verification, charter or authority ledger is implemented here.

P78-2 R2: an executed call (``ExecutedCall``: the bytes attestd drained itself, what it wrote,
the process end) is answered with ``CallOutput`` v1 plus a sealed read-only memfd passed by
SCM_RIGHTS on the same connection. For an attested kind attestd first extracts the answer with
its pinned extractor and returns only after sbox acknowledged the exact attest frame; a
non-attested kind never reaches attest.sock. A refusal before any spawn is a closed
``call.refused`` reply; a listed runner refused at admission (profile held, slot busy) gets the
same record without call identity. An unauthenticated or unlisted peer still gets no body.

P78-2 R8: the record must agree with the live watch of THIS call's profile and kind
(``live_watch``): a lockdown stop keeps standard output exactly up to its first breaching line,
a sign-in stop shows a pinned prompt, and output that ended without any stop (two EOFs) or at a
cap holds nothing the watch would have stopped on, so a backend that skipped the watch is
refused (M23).
"""

import asyncio
import hashlib
import math
import os
import re
import socket
import struct
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader_domain.brain_wire import BrainReason
from trader_safebox import wire
from trader_safebox.attestd import account_protocol as account_wire
from trader_safebox.attestd.account_protocol import (
    AccountOperationLookup,
    AccountOperationRequest,
    AccountProtocolError,
)
from trader_safebox.attestd.answer import extract_answer
from trader_safebox.attestd.call_fault_execution import ObservedToolFault
from trader_safebox.attestd.drain import DRAIN_STOPS, Drained
from trader_safebox.attestd.helper_client import (
    HelperError,
    HelperHeldError,
    TerminalReceipt,
    now,
)
from trader_safebox.attestd.live_watch import LiveScan, watch_for
from trader_safebox.attestd.local_render_protocol import (
    LocalRenderReplyV1,
    LocalRenderRequestV1,
    encode_local_rendered,
)
from trader_safebox.attestd.native_terminal_contract_proposal import (
    NativeCallTerminalV1,
    from_closed_execution,
)
from trader_safebox.attestd.output import OutputError, seal_output
from trader_safebox.attestd.output import digest as sha256_hex
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    AttestRequest,
    BoundCall,
    CallRun,
    CallRunV2,
    NativeCallRun,
    ProtocolError,
    SignInCancel,
    SignInCode,
    SignInStart,
    bind_call,
    decode_call,
    decode_request,
    encode_relay,
)
from trader_safebox.attestd.render import PromptDigests, RenderedPrompt, render_prompt
from trader_safebox.attestd.render import digests as prompt_digests
from trader_safebox.attestd.reply import (
    MAX_EXIT_CODE,
    MAX_SIGNAL,
    CallOutput,
    OutputStop,
    PreSpawnCode,
    admission_fault,
    encode_output,
    encode_prespawn,
    prespawn_fault_for_call,
)
from trader_safebox.attestd.signin import (
    FINAL_RELAY_STATES,
    PeerIdentity,
    SignInError,
    SignInRelay,
)
from trader_safebox.attestd.slots import SlotBusyError, SlotPool, SlotRefusedError
from trader_safebox.attestd.spawn_profile import (
    SCHEMALESS_KIND_NAMES,
    LaunchProfile,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
)
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusOutput,
    StatusProtocolError,
    encode_status_reply,
)

if TYPE_CHECKING:
    from trader_safebox.attestd.account_execution import HelperAccountExecution
    from trader_safebox.attestd.status_execution import HelperStatusExecution

_LENGTH_BYTES = 4
_CREDENTIALS = struct.Struct("3i")
_HASH = re.compile(r"[0-9a-f]{64}")
_SEND_RETRY_S: Final = 0.001
_MAX_NS: Final = 2**63 - 1


class ServiceRefusedError(ValueError):
    """A constant local refusal; never includes a prompt, backend exception or credential."""


class _UnacknowledgedError(ServiceRefusedError):
    """sbox did not acknowledge exactly these frame bytes: no reply, no answer."""


@dataclass(frozen=True, slots=True)
class ExecutedCall:
    """The trusted backend's record of one executed call; never caller data.

    ``rendered`` is what attestd wrote (``render.render_prompt``; None exactly for STATUS and
    VERSION, which run a frozen command row), ``drained`` what it read itself
    (``drain.drain_owned_pipes`` under ``live_watch.watch_for`` of the call: its cap, sign-in
    and lockdown stops), ``stop`` the owner's own stop (deadline, cancel, RSS cap, spawn error)
    and the process end as the IMAGE helper reported it.
    """

    rendered: RenderedPrompt | None
    drained: Drained
    exit_code: int | None
    signal: int | None
    stop: OutputStop | None
    t_start_ns: int
    t_end_ns: int
    terminal_receipt: TerminalReceipt | None = None
    account_context_format: str | None = None


@dataclass(frozen=True, slots=True)
class ClosedExecutedReply:
    """One original output/FD plus the closed ordinary completion companion."""

    output_document: bytes | None
    output_descriptor: int | None
    terminal_document: bytes


@dataclass(frozen=True, slots=True)
class PreSpawnRefusal:
    """The trusted backend refused a bound call before any process started."""

    code: PreSpawnCode


type BackendResult = wire.AttestFrame | ObservedToolFault | ExecutedCall | PreSpawnRefusal
type _Reply = tuple[bytes, int | None]


class ExecutionPort(Protocol):
    """Future SAFE_BOX/IMAGE backend owns charter, actual pipe bytes and execution limits.

    An implementation must cancel its operation when this await is cancelled. A test double
    demonstrates coordination only; returning a frame is not proof of an actual CLI call.
    """

    async def execute(self, call: BoundCall) -> BackendResult: ...


async def _bound_execution_result(execution: ExecutionPort, call: BoundCall) -> BackendResult:
    """Expose only the explicit pre-render binding refusal for this admitted call."""
    try:
        return await execution.execute(call)
    except HelperHeldError as error:
        if str(error) != "CHARTER_BINDING_REFUSED":
            raise
        return PreSpawnRefusal(PreSpawnCode.CHARTER_BINDING_REFUSED)


class LocalRenderPort(Protocol):
    async def render_local(
        self, call: BoundCall, request: LocalRenderRequestV1
    ) -> LocalRenderReplyV1: ...


class AttestationPort(Protocol):
    """Return exactly True only after the actual trusted receiver acknowledges these fields."""

    async def submit(self, frame: wire.NativeAttestFrame) -> bool: ...


class _PeerSocket(Protocol):
    @property
    def family(self) -> int: ...

    def fileno(self) -> int: ...

    def getsockopt(self, level: int, option: int, size: int) -> bytes: ...


def _seconds(milliseconds: int | None) -> float:
    if type(milliseconds) is not int or milliseconds <= 0:
        raise ServiceRefusedError("whole-frame timeout is not configured")
    try:
        seconds = milliseconds / 1000
    except OverflowError:
        raise ServiceRefusedError("invalid whole-frame timeout") from None
    if not math.isfinite(seconds):
        raise ServiceRefusedError("invalid whole-frame timeout")
    return seconds


def peer_uid(writer: asyncio.StreamWriter) -> int:
    """Use Linux kernel credentials of this AF_UNIX connection, never a JSON field."""
    return peer_identity(writer).uid


def peer_identity(writer: asyncio.StreamWriter) -> PeerIdentity:
    """Bind sign-in control to the actual runner PROCESS as well as its provider uid."""
    option = getattr(socket, "SO_PEERCRED", None)
    raw_socket = writer.get_extra_info("socket")
    if type(option) is not int or raw_socket is None:
        raise ServiceRefusedError("peer credentials unavailable")
    peer = cast("_PeerSocket", raw_socket)
    if peer.family != socket.AF_UNIX:
        raise ServiceRefusedError("local socket required")
    try:
        credentials = peer.getsockopt(socket.SOL_SOCKET, option, _CREDENTIALS.size)
        pid, uid, gid = _CREDENTIALS.unpack(credentials)
    except (OSError, struct.error):
        raise ServiceRefusedError("invalid peer credentials") from None
    if pid <= 0 or uid < 0 or gid < 0:
        raise ServiceRefusedError("invalid peer credentials")
    return PeerIdentity(int(uid), int(pid))


async def read_call(reader: asyncio.StreamReader, *, frame_timeout_ms: int) -> NativeCallRun:
    """One timeout covers prefix AND body, so another byte never renews the allowance."""
    async with asyncio.timeout(_seconds(frame_timeout_ms)):
        header = await reader.readexactly(_LENGTH_BYTES)
        length = int.from_bytes(header, "big")
        if not 0 < length <= MAX_CALL_BYTES:
            raise ProtocolError("invalid call frame size")
        body = await reader.readexactly(length)
        return decode_call(body)


async def read_request(reader: asyncio.StreamReader, *, frame_timeout_ms: int) -> AttestRequest:
    """R7 shares the authenticated socket and whole-frame bound with existing call.run."""
    async with asyncio.timeout(_seconds(frame_timeout_ms)):
        header = await reader.readexactly(_LENGTH_BYTES)
        length = int.from_bytes(header, "big")
        if not 0 < length <= MAX_CALL_BYTES:
            raise ProtocolError("invalid request frame size")
        return decode_request(await reader.readexactly(length))


def _checked_frame(call: BoundCall, value: wire.NativeAttestFrame) -> wire.NativeAttestFrame:
    if type(value) not in (wire.AttestFrame, wire.ArmingAttestFrame):
        raise ServiceRefusedError("invalid backend result")
    if not call.request.attested:
        # P78-2 R1: a FORECASTER/ADVISOR/PROBE/STATUS/VERSION run never reaches attest.sock.
        raise ServiceRefusedError("a non-attested call kind has no attest frame")
    frame = wire.decode_attest(wire.encode(value))
    request = call.request
    operation = request.arming_operation_record_hash if isinstance(request, CallRunV2) else None
    if (
        isinstance(frame, wire.ArmingAttestFrame)
        and frame.arming_operation_record_hash != operation
    ) or (not isinstance(frame, wire.ArmingAttestFrame) and operation is not None):
        raise ServiceRefusedError("backend ARMING operation differs")
    if (
        frame.provider_id,
        frame.call_id,
        frame.episode_id,
        frame.call_kind,
        frame.role,
        frame.model,
        frame.cli_version,
    ) != (
        call.profile.provider,
        request.call_id,
        request.episode_id,
        request.kind,
        request.role,
        request.model,
        call.profile.version,
    ):
        raise ServiceRefusedError("backend result is not bound to this call")
    digests = (
        frame.charter_core_sha256,
        frame.system_sha256,
        frame.prompt_sha256,
        frame.answer_sha256,
    )
    if any(_HASH.fullmatch(digest) is None for digest in digests):
        raise ServiceRefusedError("invalid backend digest")
    if hashlib.sha256(frame.answer_bytes.encode("utf-8")).hexdigest() != frame.answer_sha256:
        raise ServiceRefusedError("answer bytes differ from their digest")
    if frame.t_end_ns < frame.t_start_ns:
        raise ServiceRefusedError("invalid backend interval")
    return frame


def _frame_payload(frame: wire.NativeAttestFrame) -> bytes:
    payload = wire.encode(frame)
    if len(payload) > MAX_CALL_BYTES:
        raise ServiceRefusedError("backend frame exceeds transport bound")
    return payload


def _optional(value: int | None, low: int, high: int) -> int | None:
    if value is not None and (type(value) is not int or not low <= value <= high):
        raise ServiceRefusedError("invalid process end")
    return value


def _checked_execution(
    call: BoundCall, value: ExecutedCall
) -> tuple[PromptDigests | None, OutputStop | None]:
    """The record must be native, bound to exactly what attestd renders for THIS call."""
    if type(value) is not ExecutedCall or type(value.drained) is not Drained:
        raise ServiceRefusedError("invalid executed call")
    value.drained.__post_init__()
    exit_code = _optional(value.exit_code, 0, MAX_EXIT_CODE)
    signal = _optional(value.signal, 1, MAX_SIGNAL)
    if exit_code is not None and signal is not None:
        raise ServiceRefusedError("invalid process end")
    if value.stop is not None and (type(value.stop) is not OutputStop or value.stop in DRAIN_STOPS):
        raise ServiceRefusedError("invalid owner stop")
    start, end = value.t_start_ns, value.t_end_ns
    if type(start) is not int or type(end) is not int or not 0 <= start <= end <= _MAX_NS:
        raise ServiceRefusedError("invalid execution interval")
    found: PromptDigests | None = None
    if call.request.kind.value in SCHEMALESS_KIND_NAMES:
        if value.rendered is not None:
            raise ServiceRefusedError("a frozen command run has no prompt")
        call.profile.frozen_command(call.request.kind.value)
    else:
        rendered = value.rendered
        if type(rendered) is not RenderedPrompt:
            raise ServiceRefusedError("executed call has no rendered prompt")
        expected = render_prompt(call, rendered.charter_core.decode("utf-8"))
        if expected != rendered:
            raise ServiceRefusedError("written bytes differ from this call's rendering")
        found = prompt_digests(rendered)
    _check_live(call, value)
    stop = value.drained.stop if value.drained.stop is not None else value.stop
    return found, stop


def _check_live(call: BoundCall, value: ExecutedCall) -> None:
    """The drained bytes agree with this call's live watch (R8; a skipped watch is M23).

    The drainer reads every complete line and, at EOF, the last one, so an ordinary end (no
    stop at all) and a cap stop keep nothing the watch stops on. A record that the owner stopped
    itself (deadline, cancel, RSS cap, spawn error) carries whatever was read and is not judged.
    """
    drained = value.drained
    scan = LiveScan(watch_for(call.profile, call.request.kind.value))
    out, err = drained.stdout, drained.stderr
    if drained.lockdown:
        agrees = scan.breach(out, len(out), eof=True) == len(out)
    elif drained.stop is OutputStop.SIGN_IN_PROMPT:
        agrees = scan.prompt(err, len(err), eof=True)
    elif drained.stop is OutputStop.OUTPUT_LIMIT or value.stop is None:
        eof = drained.stop is None
        agrees = not scan.prompt(err, len(err), eof=eof) and (
            scan.breach(out, len(out), eof=eof) is None
        )
    else:
        agrees = True
    if not agrees:
        raise ServiceRefusedError("drained output disagrees with this call's live watch")


def _close_quietly(descriptor: int) -> None:
    try:
        os.close(descriptor)
    except OSError:
        return


def _admitted_error(
    primary: BaseException | None,
    interrupted: asyncio.CancelledError | None,
    errors: list[BaseException],
) -> BaseException | None:
    if interrupted is not None and not isinstance(primary, asyncio.CancelledError):
        if primary is None:
            primary = interrupted
        else:
            errors = [*errors, interrupted]
    if primary is not None:
        return (
            BaseExceptionGroup("admitted call and owned cleanup", [primary, *errors])
            if errors
            else primary
        )
    if len(errors) == 1:
        return errors[0]
    return BaseExceptionGroup("admitted owned cleanup", errors) if errors else None


async def _join_admitted(
    work: asyncio.Task[_Reply],
    disconnect: asyncio.Task[bytes],
) -> tuple[asyncio.CancelledError | None, tuple[BaseException, ...]]:
    """Join the same owned children without forwarding caller cancellation twice."""

    def cancel_owned(task: asyncio.Task[object]) -> tuple[object, int] | None:
        if task.done() or task.cancelling():
            return None
        token = object()
        if task.cancel(token):
            return token, task.cancelling()
        return None

    def failure(
        task: asyncio.Task[object],
        issued: tuple[object, int] | None,
    ) -> BaseException | None:
        try:
            task.result()
        except BaseException as error:  # noqa: BLE001 -- Every actual child failure is returned to the original owner.
            if (
                isinstance(error, asyncio.CancelledError)
                and issued is not None
                and error.args == (issued[0],)
                and task.cancelling() == issued[1]
            ):
                return None
            return error
        return None

    work_cancel, disconnect_cancel = cancel_owned(work), cancel_owned(disconnect)
    joined = asyncio.gather(work, disconnect, return_exceptions=True)
    cancelled: asyncio.CancelledError | None = None
    while not joined.done():
        try:
            await asyncio.shield(joined)
        except asyncio.CancelledError as error:
            if cancelled is None:
                cancelled = error
    joined.result()
    errors = (failure(work, work_cancel), failure(disconnect, disconnect_cancel))
    return cancelled, tuple(error for error in errors if error is not None)


async def _send_with_descriptor(writer: asyncio.StreamWriter, frame: bytes, fd: int) -> None:
    """Pass ``fd`` by SCM_RIGHTS with the first reply bytes; the transport must be idle."""
    raw = writer.get_extra_info("socket")
    if raw is None:
        raise ServiceRefusedError("descriptor handoff needs a local socket")
    peer = cast("_PeerSocket", raw)
    if peer.family != socket.AF_UNIX or writer.transport.get_write_buffer_size() != 0:
        raise ServiceRefusedError("descriptor handoff needs an idle local socket")
    copy = os.dup(peer.fileno())
    try:
        duplicate = socket.socket(fileno=copy)
    except OSError:
        _close_quietly(copy)
        raise
    try:
        sent: int | None = None
        while sent is None:
            try:
                sent = socket.send_fds(duplicate, [frame], [fd])
            except (BlockingIOError, InterruptedError):
                await asyncio.sleep(_SEND_RETRY_S)
        if sent <= 0:
            raise ServiceRefusedError("descriptor handoff sent nothing")
        if sent < len(frame):
            writer.write(frame[sent:])
            await writer.drain()
    finally:
        duplicate.close()


class AttestServer:
    """One-frame connections with an explicitly shared authoritative lease pool.

    Unknown profile pins and missing trusted dependencies refuse. This component does not
    turn an injected fake backend/receiver into a verified service or an authority.
    """

    def __init__(  # noqa: PLR0913 - Explicit owners share one existing admission pool.
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        *,
        execution: ExecutionPort | None = None,
        attestation: AttestationPort | None = None,
        frame_timeout_ms: int | None = None,
        signin: SignInRelay | None = None,
        status: "HelperStatusExecution | None" = None,
        account_operations: "HelperAccountExecution | None" = None,
        local_render: LocalRenderPort | None = None,
    ) -> None:
        if type(profiles) is not ProfileTable or type(slots) is not SlotPool:
            raise ServiceRefusedError("invalid admission domain")
        if not slots.matches(profiles):
            raise ServiceRefusedError("pool and profiles differ")
        if frame_timeout_ms is not None:
            _seconds(frame_timeout_ms)
        self._profiles = profiles
        self._slots = slots
        self._execution = execution
        self._attestation = attestation
        self._frame_timeout_ms = frame_timeout_ms
        if signin is not None and (type(signin) is not SignInRelay or not signin.uses(slots)):
            raise ServiceRefusedError("sign-in and call pools differ")
        self._signin = signin
        if status is not None:
            from trader_safebox.attestd.status_execution import HelperStatusExecution  # noqa: PLC0415 -- execution imports this server's legacy records.

            if type(status) is not HelperStatusExecution or not status.uses(profiles, slots):
                raise ServiceRefusedError("STATUS and call pools differ")
        self._status = status
        if account_operations is not None:
            from trader_safebox.attestd.account_execution import HelperAccountExecution  # noqa: PLC0415 - execution imports legacy server records.

            if type(
                account_operations
            ) is not HelperAccountExecution or not account_operations.uses(profiles, slots):
                raise ServiceRefusedError("account operation and call pools differ")
        self._account_operations = account_operations
        self._local_render = local_render

    def _ready(self) -> int:
        if self._execution is None or self._attestation is None:
            raise ServiceRefusedError("trusted backend unavailable")
        _seconds(self._frame_timeout_ms)
        return cast("int", self._frame_timeout_ms)

    async def start(self, listener: socket.socket) -> asyncio.AbstractServer:
        """Use an already-bound trusted listener; create no path, chmod or release state."""
        self._ready()
        if (
            listener.family != socket.AF_UNIX
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
        ):
            raise ServiceRefusedError("bound local stream listener required")
        return await asyncio.start_unix_server(self.handle_connection, sock=listener)

    async def _executed(
        self, call: BoundCall, value: ExecutedCall, attestation: AttestationPort
    ) -> _Reply:
        """CallOutput v1 for one executed call; an attested answer only after sbox's ack."""
        found, stop = _checked_execution(call, value)
        profile, request, drained = call.profile, call.request, value.drained
        answer: bytes | None = None
        if request.attested and found is not None:
            answer = extract_answer(
                profile.provider,
                drained.stdout,
                version=profile.version,
                exit_code=value.exit_code,
                signal=value.signal,
                stop=stop,
            )
        answer_sha256: str | None = None
        kind = request.kind
        operation = request.arming_operation_record_hash if isinstance(request, CallRunV2) else None
        if answer is not None and found is not None and isinstance(kind, wire.CallKind):
            frame: wire.NativeAttestFrame
            if operation is not None:
                frame = wire.ArmingAttestFrame(
                    provider_id=profile.provider,
                    call_id=request.call_id,
                    episode_id=None,
                    call_kind=kind,
                    role=request.role,
                    model=request.model,
                    cli_version=profile.version,
                    charter_core_sha256=found.charter_core_sha256,
                    system_sha256=found.system_sha256,
                    prompt_sha256=found.prompt_sha256,
                    answer_sha256=sha256_hex(answer),
                    answer_bytes=answer.decode("ascii"),
                    t_start_ns=value.t_start_ns,
                    t_end_ns=value.t_end_ns,
                    arming_operation_record_hash=operation,
                )
            else:
                if request.episode_id is None:
                    raise ServiceRefusedError("an attested answer requires its actual episode")
                frame = wire.AttestFrame(
                    provider_id=profile.provider,
                    call_id=request.call_id,
                    episode_id=request.episode_id,
                    call_kind=kind,
                    role=request.role,
                    model=request.model,
                    cli_version=profile.version,
                    charter_core_sha256=found.charter_core_sha256,
                    system_sha256=found.system_sha256,
                    prompt_sha256=found.prompt_sha256,
                    answer_sha256=sha256_hex(answer),
                    answer_bytes=answer.decode("ascii"),
                    t_start_ns=value.t_start_ns,
                    t_end_ns=value.t_end_ns,
                )
            frame = _checked_frame(call, frame)
            payload = _frame_payload(frame)
            acknowledged = await attestation.submit(frame)
            if acknowledged is not True or wire.encode(frame) != payload:
                raise _UnacknowledgedError("attestation not acknowledged for these bytes")
            answer_sha256 = frame.answer_sha256
        output = CallOutput(
            profile.provider,
            profile.runner_uid,
            request.call_id,
            request.episode_id,
            kind,
            request.role,
            request.model,
            profile.version,
            value.exit_code,
            value.signal,
            stop,
            value.t_start_ns,
            value.t_end_ns,
            len(drained.stdout),
            sha256_hex(drained.stdout),
            len(drained.stderr),
            sha256_hex(drained.stderr),
            None if found is None else found.schema_sha256,
            answer_sha256 is not None,
            answer_sha256,
            arming_operation_record_hash=operation,
        )
        data = encode_output(output)
        # No await after the descriptor exists: it is returned or never created.
        return data, seal_output(drained.stdout, drained.stderr)

    async def _executed_with_terminal(
        self,
        call: BoundCall,
        value: ExecutedCall,
        attestation: AttestationPort,
        *,
        retain_terminal: Callable[[NativeCallTerminalV1], None] | None,
    ) -> ClosedExecutedReply:
        """Keep one original output/ack and the actual successful Root retirement.

        After _executed seals a descriptor, no await or second output occurs.
        """
        # The original call owner must retain this exact pre-attestation proof
        # before an additional await. It is not a completed model/financial result.
        terminal_before_attestation = from_closed_execution(call, value, None)
        if retain_terminal is not None:
            retain_terminal(terminal_before_attestation)
        try:
            body, descriptor = await self._executed(call, value, attestation)
        except _UnacknowledgedError:
            return ClosedExecutedReply(
                None,
                None,
                terminal_before_attestation.document(
                    unavailable_reason=BrainReason.SANDBOX_UNAVAILABLE,
                    unavailable_code="attestation_unacknowledged",
                ),
            )
        except (OSError, RuntimeError, ValueError, TypeError):
            return ClosedExecutedReply(
                None,
                None,
                terminal_before_attestation.document(
                    unavailable_reason=BrainReason.CLI_ERROR,
                    unavailable_code="native_output_unavailable",
                ),
            )
        if descriptor is None:
            raise ServiceRefusedError("executed output descriptor unavailable")
        try:
            attached = from_closed_execution(call, value, body)
            return ClosedExecutedReply(body, descriptor, attached.document())
        except BaseException as primary:
            try:
                os.close(descriptor)
            except OSError as cleanup:
                raise BaseExceptionGroup(
                    "native completion and descriptor cleanup", [primary, cleanup]
                ) from None
            raise

    async def _executed_reply(
        self,
        call: BoundCall,
        value: ExecutedCall,
        attestation: AttestationPort,
        *,
        retain_terminal: Callable[[NativeCallTerminalV1], None] | None = None,
    ) -> _Reply:
        if (
            value.terminal_receipt is not None
            and value.account_context_format
            in {
                "brain.account-call-context.v1",
                "brain.account-arming-call-context.v1",
            }
            and isinstance(call.request, CallRunV2)
            and call.request.body.schema_id != "review.v2"
        ):
            closed = await self._executed_with_terminal(
                call, value, attestation, retain_terminal=retain_terminal
            )
            # This original request stack retains the actual receipt
            # across _executed's attestation await; never a second queue.
            return closed.terminal_document, closed.output_descriptor
        return await self._executed(call, value, attestation)

    async def _reply(
        self,
        call: BoundCall,
        *,
        retain_terminal: Callable[[NativeCallTerminalV1], None] | None = None,
    ) -> _Reply:
        """The reply payload and, for CallOutput only, the sealed output descriptor."""
        self._ready()
        execution, attestation = self._execution, self._attestation
        if execution is None or attestation is None:
            raise ServiceRefusedError("trusted backend unavailable")
        try:
            value = await _bound_execution_result(execution, call)
            if isinstance(value, ObservedToolFault):
                if type(value) is not ObservedToolFault:
                    raise ServiceRefusedError("invalid observed result type")
                return value.payload_for(call), None
            if isinstance(value, PreSpawnRefusal):
                if type(value) is not PreSpawnRefusal:
                    raise ServiceRefusedError("invalid refusal result type")
                if value.code is PreSpawnCode.PROFILE_HELD:
                    # Root can hold the installation after peer admission, before
                    # spawning. The existing wire omits call identity for this code.
                    return encode_prespawn(admission_fault(call.profile, value.code)), None
                return encode_prespawn(prespawn_fault_for_call(call, value.code)), None
            if isinstance(value, ExecutedCall):
                return await self._executed_reply(
                    call, value, attestation, retain_terminal=retain_terminal
                )
            frame = _checked_frame(call, value)
            payload = _frame_payload(frame)
            acknowledged = await attestation.submit(frame)
        except _UnacknowledgedError:
            raise
        except (OSError, RuntimeError, ValueError, TypeError):
            raise ServiceRefusedError("trusted backend refused") from None
        if acknowledged is not True or wire.encode(frame) != payload:
            raise ServiceRefusedError("attestation not acknowledged for these bytes")
        return payload, None

    async def _produce(self, call: BoundCall) -> bytes:
        """The byte-only reply of the paths that hand over no descriptor."""
        payload, descriptor = await self._reply(call)
        if descriptor is not None:
            _close_quietly(descriptor)
            raise ServiceRefusedError("this reply needs its descriptor handoff")
        return payload

    async def _send(self, writer: asyncio.StreamWriter, reply: _Reply, timeout_ms: int) -> None:
        payload, descriptor = reply
        frame = len(payload).to_bytes(_LENGTH_BYTES, "big") + payload
        if descriptor is None:
            writer.write(frame)
            async with asyncio.timeout(_seconds(timeout_ms)):
                await writer.drain()
            return
        async with asyncio.timeout(_seconds(timeout_ms)):
            await _send_with_descriptor(writer, frame, descriptor)

    async def _admitted_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        initial: NativeCallRun | None = None,
    ) -> None:
        """Internal path after kernel authentication; unit fixtures use synthetic profiles."""
        timeout_ms = self._ready()
        lease = self._slots.acquire(profile.provider)
        try:
            request = initial or await read_call(reader, frame_timeout_ms=timeout_ms)
            call = bind_call(request, peer_uid=profile.runner_uid, profiles=self._profiles)
            if call.profile is not profile:
                raise ServiceRefusedError("profile changed during admission")
            retained_terminal: NativeCallTerminalV1 | None = None

            def retain_terminal(terminal: NativeCallTerminalV1) -> None:
                nonlocal retained_terminal
                retained_terminal = terminal

            work, disconnect = (
                asyncio.create_task(self._reply(call, retain_terminal=retain_terminal)),
                asyncio.create_task(reader.read(1)),
            )
            reply: _Reply | None = None
            send_started = False
            primary: BaseException | None = None
            try:
                done, _ = await asyncio.wait(
                    (work, disconnect), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    primary = ServiceRefusedError("peer closed or sent another frame")
                else:
                    reply = work.result()
                    send_started = True
                    await self._send(writer, reply, timeout_ms)
            except BaseException as error:  # noqa: BLE001 -- Preserve the original handler failure through all owned cleanup.
                primary = error
            interrupted, child_errors = await _join_admitted(work, disconnect)
            errors = [error for error in child_errors if error is not primary]
            cancelled = primary if isinstance(primary, asyncio.CancelledError) else interrupted
            if reply is None and work.done() and not work.cancelled() and work.exception() is None:
                reply = work.result()
            try:
                if (
                    cancelled is not None
                    and retained_terminal is not None
                    and not send_started
                    and disconnect.cancelled()
                    and not reader.at_eof()
                ):
                    retained_reply = reply or (
                        retained_terminal.document(
                            unavailable_reason=BrainReason.CANCELLED,
                            unavailable_code="native_output_unavailable",
                        ),
                        None,
                    )
                    await self._send(writer, retained_reply, timeout_ms)
            except BaseException as cleanup:  # noqa: BLE001 -- A failed/partial delivery never erases the primary or child cleanup failures.
                errors.append(cleanup)
            finally:
                if reply is not None and reply[1] is not None:
                    try:
                        os.close(reply[1])
                    except OSError as cleanup:
                        errors.append(cleanup)
            failure = _admitted_error(primary, interrupted, errors)
            if failure is not None:
                raise failure
        finally:
            self._slots.release(lease)

    async def _local_render_reply(self, call: BoundCall, request: LocalRenderRequestV1) -> _Reply:
        if self._local_render is None:
            raise ServiceRefusedError("trusted local rendering unavailable")
        try:
            reply = await self._local_render.render_local(call, request)
        except HelperHeldError as error:
            if str(error) != "CHARTER_BINDING_REFUSED":
                raise
            fault = prespawn_fault_for_call(call, PreSpawnCode.CHARTER_BINDING_REFUSED)
            return encode_prespawn(fault), None
        return encode_local_rendered(reply, request), None

    async def _local_render_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        request: LocalRenderRequestV1,
    ) -> None:
        if profile.provider != "ollama" or self._local_render is None:
            await self._refuse_admission(writer, profile, PreSpawnCode.PROFILE_HELD)
            return
        timeout_ms = self._ready()
        lease = self._slots.acquire(profile.provider)
        try:
            call = bind_call(request.call, peer_uid=profile.runner_uid, profiles=self._profiles)
            if call.profile is not profile:
                raise ServiceRefusedError("profile changed during local rendering")
            work = asyncio.create_task(self._local_render_reply(call, request))
            disconnect = asyncio.create_task(reader.read(1))
            try:
                async with asyncio.timeout(_seconds(timeout_ms)):
                    done, _pending = await asyncio.wait(
                        (work, disconnect), return_when=asyncio.FIRST_COMPLETED
                    )
                    if disconnect in done:
                        raise ServiceRefusedError("peer closed or sent another frame")
                    await self._send(writer, work.result(), timeout_ms)
            finally:
                work.cancel()
                disconnect.cancel()
                await asyncio.gather(work, disconnect, return_exceptions=True)
        finally:
            self._slots.release(lease)

    async def _call_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        request: NativeCallRun | LocalRenderRequestV1,
    ) -> None:
        if isinstance(request, LocalRenderRequestV1):
            await self._local_render_connection(reader, writer, profile, request)
        else:
            await self._admitted_connection(reader, writer, profile, request)

    async def _refuse_admission(
        self, writer: asyncio.StreamWriter, profile: LaunchProfile, code: PreSpawnCode
    ) -> None:
        """A closed refusal for a listed runner, sent before (and instead of) reading its call."""
        payload = encode_prespawn(admission_fault(profile, code))
        await self._send(writer, (payload, None), self._ready())

    async def _close_writer(self, writer: asyncio.StreamWriter) -> None:
        """Bound flush/close with the trusted timeout; abort on refusal, timeout or cancellation."""
        closed = False
        try:
            writer.close()
            if self._frame_timeout_ms is None:
                return
            async with asyncio.timeout(_seconds(self._frame_timeout_ms)):
                await writer.wait_closed()
            closed = True
        except OSError:
            return
        finally:
            if not closed:
                writer.transport.abort()

    async def _authenticated(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        uid: int,
        identity: PeerIdentity | None = None,
    ) -> None:
        """A kernel-authenticated uid: unlisted gets nothing, a listed runner a closed reply."""
        listed = self._profiles.listed_peer(uid)
        try:
            profile = self._profiles.for_peer(uid)
        except ProfileHeldError:
            await self._refuse_admission(writer, listed, PreSpawnCode.PROFILE_HELD)
            return
        try:
            relay = self._signin
            if (
                relay is None
                and self._status is None
                and self._account_operations is None
                and self._local_render is None
            ):
                await self._admitted_connection(reader, writer, profile)
                return
            request = await read_request(reader, frame_timeout_ms=self._ready())
            if isinstance(request, AccountOperationLookup):
                await self._account_lookup_connection(reader, writer, profile, request)
            elif isinstance(request, AccountOperationRequest):
                if request.provider_id != profile.provider:
                    raise ServiceRefusedError("account operation native provider differs")
                await self._account_operation_connection(reader, writer, profile, request)
            elif isinstance(request, AccountStatusRequestV1):
                await self._status_connection(reader, writer, profile, request)
            elif isinstance(request, (CallRun, CallRunV2, LocalRenderRequestV1)):
                if relay is not None and relay.active(profile.provider):
                    await self._refuse_admission(writer, profile, PreSpawnCode.SIGN_IN_IN_PROGRESS)
                    return
                await self._call_connection(reader, writer, profile, request)
            elif identity is None or identity.uid != uid:
                raise ServiceRefusedError("authenticated process identity required")
            else:
                await self._signin_connection(reader, writer, profile, identity, request)
        except SlotBusyError:
            await self._refuse_admission(writer, listed, PreSpawnCode.SLOT_BUSY)
        except ProfileHeldError:
            await self._refuse_admission(writer, listed, PreSpawnCode.PROFILE_HELD)

    async def _account_lookup_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        request: AccountOperationLookup,
    ) -> None:
        owner = self._account_operations
        if owner is None or request.provider_id != profile.provider:
            raise ServiceRefusedError("account metadata native producer unavailable")
        work = asyncio.create_task(
            owner.lookup_metadata(
                request.operation_id,
                expected_profile=profile,
                expected_account=request.account_id,
            )
        )
        disconnected = asyncio.create_task(reader.read(1))
        try:
            done, _ = await asyncio.wait((work, disconnected), return_when=asyncio.FIRST_COMPLETED)
            if disconnected in done:
                raise ServiceRefusedError("account metadata connection closed")
            metadata = work.result()
            row = account_wire.decode(metadata.ack.raw, cap=account_wire.RPC_BYTES)
            payload = {
                **account_wire.decode(request.bytes()),
                "format": "account.operation.lookup.reply.v1",
                "record_hash": row["record_hash"],
                "stage": "UNKNOWN",
                "result_sha256": row["result_sha256"],
            }
            encoded = account_wire.canonical(payload)
            account_wire.lookup_reply(encoded, request)
            remaining = metadata.deadline_ns - now(owner.clock)
            if remaining <= 0:
                raise ServiceRefusedError("account metadata reply deadline")
            async with asyncio.timeout(remaining / 1_000_000_000):
                writer.write(len(encoded).to_bytes(_LENGTH_BYTES, "big") + encoded)
                await writer.drain()
            if now(owner.clock) >= metadata.deadline_ns:
                raise ServiceRefusedError("account metadata cleanup deadline")
        finally:
            for task in (work, disconnected):
                if not task.done():
                    task.cancel()
            await asyncio.gather(work, disconnected, return_exceptions=True)

    async def _account_operation_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        request: AccountOperationRequest,
    ) -> None:
        owner = self._account_operations
        if owner is None:
            raise ServiceRefusedError("account operation native producer unavailable")
        cancel = asyncio.Event()
        work = asyncio.create_task(owner.execute(profile, request, cancel, signin=self._signin))
        control = asyncio.create_task(self._status_control(reader, cancel))
        try:
            done, _ = await asyncio.wait((work, control), return_when=asyncio.FIRST_COMPLETED)
            if control in done:
                await work  # Local disconnect/C cannot replace genuine cleanup/completion.
                return
            result = work.result()
            # DATA notification only: native Core completion has already been independently ACKed.
            await self._send(writer, (result.raw, None), self._ready())
        except (HelperError, AccountProtocolError):
            raise ServiceRefusedError("account operation execution held") from None
        finally:
            cancel.set()
            control.cancel()
            await asyncio.gather(control, return_exceptions=True)
            if not work.done():
                await asyncio.shield(work)

    async def _status_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        request: AccountStatusRequestV1,
    ) -> None:
        status = self._status
        if status is None:
            raise ServiceRefusedError("trusted STATUS execution unavailable")
        cancel = asyncio.Event()
        work = asyncio.create_task(status.execute(profile, request, cancel, signin=self._signin))
        control = asyncio.create_task(self._status_control(reader, cancel))
        result = None
        try:
            done, _ = await asyncio.wait((work, control), return_when=asyncio.FIRST_COMPLETED)
            if control in done:
                await work  # Finish actual owned cleanup; disconnected peers get no reply.
                return
            result = work.result()
            if (
                cancel.is_set()
                and isinstance(result.metadata, StatusOutput)
                and result.metadata.output_stop is None
            ):
                result.metadata = replace(result.metadata, output_stop="CANCELLED")
            await self._send(
                writer, (encode_status_reply(result.metadata), result.descriptor), self._ready()
            )
        except (HelperError, OutputError):
            raise ServiceRefusedError("STATUS execution held") from None
        finally:
            cancel.set()
            control.cancel()
            await asyncio.gather(control, return_exceptions=True)
            try:
                if not work.done():
                    await asyncio.shield(work)
            finally:
                if work.done() and not work.cancelled() and work.exception() is None:
                    work.result().close()

    async def _status_control(self, reader: asyncio.StreamReader, cancel: asyncio.Event) -> None:
        first = await reader.read(1)
        cancel.set()
        if first == b"C":
            await reader.read(1)
        # EOF, unknown/duplicate control, extra request: cancel+cleanup and no reply.

    async def _signin_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        profile: LaunchProfile,
        identity: PeerIdentity,
        request: SignInStart | SignInCode | SignInCancel,
    ) -> None:
        """Start streams only filtered events; code/cancel use separate same-process sockets.

        The start socket owns the session. Disconnect, another input frame or send failure
        cancels the group and zeroes its ring before releasing its lease.
        """
        relay = self._signin
        if relay is None:
            raise ServiceRefusedError("sign-in relay unavailable")
        timeout_ms = self._ready()
        if isinstance(request, SignInCode):
            event = await relay.code(profile, request.session_id, request.code, peer=identity)
            await self._send(writer, (encode_relay(event), None), timeout_ms)
            return
        if isinstance(request, SignInCancel):
            event = await relay.cancel(profile, request.session_id, peer=identity)
            await self._send(writer, (encode_relay(event), None), timeout_ms)
            return
        session_id = await relay.start(profile, request.account_id, peer=identity)
        disconnect = asyncio.create_task(reader.read(1))
        pending: asyncio.Task[object] | None = None
        try:
            while True:
                next_event = asyncio.create_task(
                    relay.next_event(profile, session_id, peer=identity)
                )
                pending = cast("asyncio.Task[object]", next_event)
                done, _ = await asyncio.wait(
                    (next_event, disconnect), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    raise ServiceRefusedError("sign-in peer disconnected or sent another frame")
                event = next_event.result()
                await self._send(writer, (encode_relay(event), None), timeout_ms)
                if event.state in FINAL_RELAY_STATES:
                    return
        finally:
            if pending is not None:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            disconnect.cancel()
            await asyncio.gather(disconnect, return_exceptions=True)
            await relay.forget(profile, session_id, peer=identity)

    async def handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Only this callback authenticates a peer; an unlisted one never gets a body."""
        try:
            self._ready()
            identity = peer_identity(writer)
            await self._authenticated(reader, writer, identity.uid, identity)
        except (
            ServiceRefusedError,
            ProtocolError,
            StatusProtocolError,
            ProfileError,
            SignInError,
            SlotRefusedError,
            wire.WireError,
            asyncio.IncompleteReadError,
            ConnectionError,
            TimeoutError,
        ):
            return
        finally:
            await self._close_writer(writer)
