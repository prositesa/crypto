"""B6/SI6A deny-only attestd client proposal; no SAFE_BOX imports or success backend.

Owner document: .cache/si-design/PLAN.md 4.7 and Brain AMENDMENT 6/B13.
CallFault v1 is independently mirrored from the frozen a06c7 wire contract.
A raw decoded FaultReply is untrusted. Only an actual one-call AF_UNIX exchange,
authenticated by kernel SO_PEERCRED uid1120 before text is sent, can mint a receipt.
The endpoint and whole-exchange timeout must be explicitly supplied by trusted
composition. Missing dependencies remain HELD; no production release is inferred.
"""

import asyncio
import hashlib
import json
import math
import os
import re
import socket
import stat
import struct
from contextlib import suppress
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol, cast
from weakref import WeakSet

from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_ids import MAX_INT64, AccountId
from trader_domain.brain_invocation import OriginalCallWindowV1
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
    InvocationMetadataV2,
    ManagementCallRequest,
    NativeBrainRequest,
    NativeCallCompletionV1,
    NativeCallOutputCompletionV1,
    WorkCallRequestV2,
    native_request,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import Clock, ClockBracketRead
from trader_harness.providers.local.rendered import LocalRenderedInputs, decode_local_rendered
from trader_harness.supervisor import account_control, attest_output
from trader_harness.supervisor.attest_result import ProbeOutput, result_from_output

CallKind = attest_output.CallKind
RunKind = attest_output.RunKind

MAX_CALL_BYTES: Final = 512 * 1024
_MAX_SYSTEM_BYTES: Final = 32 * 1024
_MAX_USER_BYTES: Final = 96 * 1024
_MAX_TOKEN_BYTES: Final = 128
_MAX_ROLE_BYTES: Final = 64
_LENGTH_BYTES: Final = 4
_MILLISECONDS: Final = 1000
_ATTESTD_UID: Final = 1120
_RUNNER_UIDS: Final = frozenset(range(1131, 1140))
_ATTESTD_PATH: Final = Path("/run/brain/attestd.sock")
_CREDENTIALS: Final = struct.Struct("3i")
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ROLE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_FIELDS: Final = frozenset(
    {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "call_id",
        "episode_id",
        "kind",
        "role",
        "model",
        "code",
    }
)


def _same_identity(left: object, right: object) -> bool:
    """Runtime identity validation without narrowing a validated value to Any."""
    return left is right


class ClientHeldError(ValueError):
    """A fixed local refusal, never raw peer data or a transport exception."""


class FaultCode(StrEnum):
    TOOL_EVENT = "TOOL_EVENT"


def _text(value: object, maximum: int, *, empty: bool = False) -> str:
    if type(value) is not str or "\x00" in value or (not value and not empty):
        raise ClientHeldError("invalid fault text")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise ClientHeldError("invalid fault text") from None
    if size > maximum:
        raise ClientHeldError("fault text exceeds its bound")
    return value


def _token(value: object) -> str:
    text = _text(value, _MAX_TOKEN_BYTES)
    if _TOKEN.fullmatch(text) is None:
        raise ClientHeldError("invalid fault identifier")
    return text


def _uid(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ClientHeldError("invalid fault uid")
    return value


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    row: dict[str, object] = {}
    for key, value in pairs:
        if key in row:
            raise ClientHeldError("duplicate fault field")
        row[key] = value
    return row


def _no_number(_value: str) -> object:
    raise ClientHeldError("unsupported fault number")


@dataclass(frozen=True, slots=True)
class FaultReply:
    """Raw codec data with no constructor claim of peer authentication."""

    provider_id: ProviderId
    runner_uid: int
    call_id: str
    episode_id: str | None
    kind: CallKind
    role: str
    model: str
    code: FaultCode

    arming_operation_record_hash: str | None = None

    def __post_init__(self) -> None:
        if (
            type(self.provider_id) is not ProviderId
            or type(self.kind) is not CallKind
            or type(self.code) is not FaultCode
            or not _same_identity(self.code, FaultCode.TOOL_EVENT)
            or _ROLE.fullmatch(_text(self.role, _MAX_ROLE_BYTES)) is None
        ):
            raise ClientHeldError("invalid fault fields")
        _uid(self.runner_uid)
        if self.arming_operation_record_hash is not None:
            if (
                self.episode_id is not None
                or re.fullmatch(r"[0-9a-f]{64}", self.arming_operation_record_hash) is None
                or (self.kind, self.role)
                not in ((CallKind.RISK, "RISK"), (CallKind.ARMING, "FINAL"))
            ):
                raise ClientHeldError("closed ARMING fault differs")
        else:
            _token(self.episode_id)
        for value in (self.call_id, self.model):
            _token(value)


def _fault_bytes(fault: FaultReply) -> bytes:
    fault.__post_init__()
    value = {
        "type": "call.fault",
        "version": "1",
        "provider_id": fault.provider_id.value,
        "runner_uid": fault.runner_uid,
        "call_id": fault.call_id,
        "episode_id": fault.episode_id,
        "kind": fault.kind.value,
        "role": fault.role,
        "model": fault.model,
        "code": fault.code.value,
        **(
            {"arming_operation_record_hash": fault.arming_operation_record_hash}
            if fault.arming_operation_record_hash is not None
            else {}
        ),
    }
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )


def decode_fault_payload(data: bytes) -> FaultReply:
    """Independent strict mirror, never an authentication or classification entry."""
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise ClientHeldError("invalid fault bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ClientHeldError("invalid fault JSON") from None
    fields = (
        _FIELDS | {"arming_operation_record_hash"}
        if isinstance(value, dict) and "arming_operation_record_hash" in value
        else _FIELDS
    )
    if type(value) is not dict or set(value) != fields:
        raise ClientHeldError("missing or unknown fault field")
    row = cast("dict[str, object]", value)
    if row["type"] != "call.fault" or row["version"] != "1":
        raise ClientHeldError("unsupported fault protocol")
    try:
        provider = ProviderId(_token(row["provider_id"]))
        kind = CallKind(_token(row["kind"]))
        code = FaultCode(_token(row["code"]))
    except ValueError:
        raise ClientHeldError("unknown fault identity or code") from None
    fault = FaultReply(
        provider,
        _uid(row["runner_uid"]),
        _token(row["call_id"]),
        None if row["episode_id"] is None else _token(row["episode_id"]),
        kind,
        _text(row["role"], _MAX_ROLE_BYTES),
        _token(row["model"]),
        code,
        arming_operation_record_hash=cast("str | None", row.get("arming_operation_record_hash")),
    )
    if _fault_bytes(fault) != data:
        raise ClientHeldError("fault is not canonical")
    return fault


def _request_digest(request: NativeBrainRequest) -> str:
    try:
        checked = native_request(request)
        data = checked.model_dump_json(warnings="error").encode("utf-8")
    except (ValueError, TypeError):
        raise ClientHeldError("invalid native request") from None
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class CallContext:
    """Explicit upstream invocation identity; no episode/kind/PROBE guesses."""

    provider_id: ProviderId
    runner_uid: int
    call_id: str
    episode_id: str | None
    kind: CallKind | RunKind
    request: NativeBrainRequest = field(repr=False)
    schema_json: str | None = field(default=None, repr=False)
    probe_only: bool = False
    expected_charter_sha256: str | None = None
    executed_metadata: InvocationMetadataV2 | None = None
    ordinary_window: OriginalCallWindowV1 | None = None
    arming_operation_record_hash: str | None = None
    _snapshot: str = field(init=False, repr=False)
    _stamp: tuple[object, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._check_invocation()
        _token(self.call_id)
        self._check_episode()
        snapshot = _request_digest(self.request)
        object.__setattr__(self, "_snapshot", snapshot)
        object.__setattr__(self, "_stamp", self._current_stamp())

    def _check_work_invocation(self) -> None:
        if isinstance(self.request, WorkCallRequestV2):
            if self.executed_metadata is None or (
                self.executed_metadata.work_declared_record_hash
                != self.request.declaration_record_hash
                or self.executed_metadata.call_id != self.call_id
                or self.executed_metadata.expected_charter_sha256 != self.expected_charter_sha256
                or self.executed_metadata.request_sha256 != request_sha256(self.request)
                or (
                    self.executed_metadata.provider_id,
                    self.executed_metadata.runner_uid,
                    self.executed_metadata.episode_id,
                    self.executed_metadata.kind.value,
                    self.executed_metadata.output_schema_id,
                    self.executed_metadata.deadline_utc_ns,
                )
                != (
                    self.provider_id,
                    self.runner_uid,
                    self.episode_id,
                    self.kind.value,
                    self.request.output_schema_id,
                    self.request.deadline_utc_ns,
                )
            ):
                raise ClientHeldError("original WORK metadata required")
        elif self.executed_metadata is not None:
            raise ClientHeldError("WORK metadata on an ordinary call")

    def _check_ordinary_window(self) -> None:
        if self.ordinary_window is not None and (
            type(self.request) is not BrainCallRequest
            or self.request.purpose is not CallPurpose.DECISION
            or self.executed_metadata is not None
            or self.probe_only
        ):
            raise ClientHeldError("ordinary operation window on another invocation")

    def _check_invocation(self) -> None:
        self._check_work_invocation()
        self._check_ordinary_window()
        if self.expected_charter_sha256 is not None and (
            type(self.expected_charter_sha256) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.expected_charter_sha256) is None
            or self.request.purpose is not CallPurpose.DECISION
        ):
            raise ClientHeldError("invalid expected charter binding")
        if type(self.request) is ManagementCallRequest and (
            self.kind is not CallKind.FINAL
            or self.probe_only
            or self.episode_id != self.request.scope.episode_id
        ):
            raise ClientHeldError("explicit management FINAL scope required")
        if type(self.provider_id) is not ProviderId or type(self.kind) not in (CallKind, RunKind):
            raise ClientHeldError("invalid explicit invocation context")
        if (
            _uid(self.runner_uid) not in _RUNNER_UIDS
            or self.runner_uid != UID_OF[self.provider_id] + 30
            or type(self.probe_only) is not bool
        ):
            raise ClientHeldError("invalid explicit invocation context")
        probe_kind = type(self.kind) is RunKind and self.kind in (
            RunKind.PROBE,
            RunKind.STATUS,
            RunKind.VERSION,
        )
        if probe_kind and (not self.probe_only or self.request.purpose is not CallPurpose.PROBE):
            raise ClientHeldError("PROBE/STATUS/VERSION requires explicit probe_only")
        if self.probe_only and not probe_kind:
            raise ClientHeldError("probe_only requires STATUS/VERSION or PROBE")
        decision_kind = type(self.kind) is CallKind or self.kind in (
            RunKind.FORECASTER,
            RunKind.ADVISOR,
        )
        expected = CallPurpose.DECISION if decision_kind else CallPurpose.PROBE
        if self.request.purpose is not expected:
            raise ClientHeldError("PROBE invocation mapping is not implemented")
        if self.schema_json is not None:
            text = _text(self.schema_json, 32 * 1024)
            if not text.isascii():
                raise ClientHeldError("schema text must be ASCII")
            try:
                schema: object = json.loads(
                    text, object_pairs_hook=_pairs, parse_constant=_no_number
                )
            except (ValueError, RecursionError):
                raise ClientHeldError("invalid schema JSON") from None
            if type(schema) is not dict:
                raise ClientHeldError("schema must be an object")

    def _check_episode(self) -> None:
        if self.arming_operation_record_hash is not None:
            if (
                re.fullmatch(r"[0-9a-f]{64}", self.arming_operation_record_hash) is None
                or self.episode_id is not None
                or self.ordinary_window is None
                or self.expected_charter_sha256 is None
                or (self.kind.value, self.request.role.value, self.request.output_schema_id)
                not in (("RISK", "RISK", "brain.advisor.v1"), ("ARMING", "FINAL", "arming.v1"))
            ):
                raise ClientHeldError("closed ARMING invocation required")
            return
        if self.episode_id is None:
            if type(self.kind) is not RunKind or self.kind not in (
                RunKind.FORECASTER,
                RunKind.PROBE,
                RunKind.STATUS,
                RunKind.VERSION,
            ):
                raise ClientHeldError("a discussion or attested invocation requires its episode")
        else:
            _token(self.episode_id)

    def _current_stamp(self) -> tuple[object, ...]:
        return (
            self.provider_id,
            self.runner_uid,
            self.call_id,
            self.episode_id,
            self.kind,
            self.schema_json,
            self.probe_only,
            self.expected_charter_sha256,
        )

    def require(self, request: NativeBrainRequest) -> None:
        if self._current_stamp() != self._stamp:
            raise ClientHeldError("request or context changed")
        self._check_invocation()
        _token(self.call_id)
        self._check_episode()
        if (
            self._current_stamp() != self._stamp
            or _request_digest(self.request) != self._snapshot
            or _request_digest(request) != self._snapshot
        ):
            raise ClientHeldError("request or context changed")

    def require_fault(self, fault: FaultReply) -> None:
        self.require(self.request)
        if (
            type(self.kind) is not CallKind
            or type(fault) is not FaultReply
            or (
                fault.provider_id,
                fault.runner_uid,
                fault.call_id,
                fault.episode_id,
                fault.kind,
                fault.role,
                fault.model,
            )
            != (
                self.provider_id,
                self.runner_uid,
                self.call_id,
                self.episode_id,
                self.kind,
                self.request.role.value,
                self.request.model_id,
            )
        ):
            raise ClientHeldError("fault is not bound to this invocation")
        if fault.arming_operation_record_hash != self.arming_operation_record_hash:
            raise ClientHeldError("fault ARMING operation differs")
        fault.__post_init__()

    def require_output(self, output: attest_output.CallOutput) -> None:
        self.require(self.request)
        if type(output) is not attest_output.CallOutput or (
            output.provider_id,
            output.runner_uid,
            output.call_id,
            output.episode_id,
            output.kind,
            output.role,
            output.model,
        ) != (
            self.provider_id.value,
            self.runner_uid,
            self.call_id,
            self.episode_id,
            self.kind,
            self.request.role.value,
            self.request.model_id,
        ):
            raise ClientHeldError("output is not bound to this invocation")
        if output.arming_operation_record_hash != self.arming_operation_record_hash:
            raise ClientHeldError("output ARMING operation differs")
        output.__post_init__()
        expected = (
            None
            if self.schema_json is None
            else hashlib.sha256(self.schema_json.encode("ascii")).hexdigest()
        )
        if output.schema_sha256 != expected:
            raise ClientHeldError("output schema differs from this invocation")

    def require_prespawn(self, fault: attest_output.PreSpawnFault) -> None:
        self.require(self.request)
        if type(fault) is not attest_output.PreSpawnFault:
            raise ClientHeldError("invalid pre-spawn refusal")
        if (fault.provider_id, fault.runner_uid) != (self.provider_id.value, self.runner_uid):
            raise ClientHeldError("pre-spawn refusal is not bound to this invocation")
        if fault.code in attest_output.ADMISSION_CODES:
            if any(
                value is not None
                for value in (fault.call_id, fault.episode_id, fault.kind, fault.role, fault.model)
            ):
                raise ClientHeldError("admission refusal carries a call identity")
            if fault.arming_operation_record_hash is not None:
                raise ClientHeldError("admission refusal carries an ARMING identity")
            return
        if fault.arming_operation_record_hash != self.arming_operation_record_hash:
            raise ClientHeldError("pre-spawn ARMING operation differs")
        if (
            fault.call_id,
            fault.episode_id,
            fault.kind,
            fault.role,
            fault.model,
        ) != (
            self.call_id,
            self.episode_id,
            self.kind,
            self.request.role.value,
            self.request.model_id,
        ):
            raise ClientHeldError("pre-spawn refusal is not bound to this invocation")


def encode_call_payload(context: CallContext, request: NativeBrainRequest) -> bytes:
    """Mirror only the six SI6A request fields, not the brain.sock envelope."""
    if type(context) is not CallContext:
        raise ClientHeldError("native explicit context required")
    context.require(request)
    body = {
        "system_text": _text(request.system_text, _MAX_SYSTEM_BYTES, empty=True),
        "user_text": _text(request.user_text, _MAX_USER_BYTES),
    }
    if context.schema_json is not None:
        body["schema_id"] = request.output_schema_id
        body["schema_json"] = context.schema_json
    value = {
        "call_id": context.call_id,
        "episode_id": context.episode_id,
        "kind": context.kind.value,
        "role": _text(request.role.value, _MAX_ROLE_BYTES),
        "model": _token(request.model_id),
        "body": body,
    }
    if context.expected_charter_sha256 is not None:
        value["version"] = "2"
        value["expected_charter_sha256"] = context.expected_charter_sha256
    if context.arming_operation_record_hash is not None:
        value["arming_operation_record_hash"] = context.arming_operation_record_hash
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(data) > MAX_CALL_BYTES:
        raise ClientHeldError("call exceeds transport bound")
    return data


class _PeerSocket(Protocol):
    @property
    def family(self) -> int: ...
    def fileno(self) -> int: ...
    def getpeername(self) -> object: ...
    def getsockopt(self, level: int, option: int, size: int) -> bytes: ...


class _PauseTransport(Protocol):
    def pause_reading(self) -> None: ...
    def resume_reading(self) -> None: ...


def _peer_stamp(writer: asyncio.StreamWriter) -> tuple[int, int, int, int, int]:
    """Read real kernel credentials, never an expected_uid or fixture integer."""
    raw = writer.get_extra_info("socket")
    option = getattr(socket, "SO_PEERCRED", None)
    if raw is None or type(option) is not int:
        raise ClientHeldError("kernel peer credentials unavailable")
    peer = cast("_PeerSocket", raw)
    if peer.family != socket.AF_UNIX:
        raise ClientHeldError("local UNIX peer required")
    try:
        pid, uid, gid = _CREDENTIALS.unpack(
            peer.getsockopt(socket.SOL_SOCKET, option, _CREDENTIALS.size)
        )
        descriptor = os.fstat(peer.fileno())
        address = peer.getpeername()
    except (OSError, struct.error):
        raise ClientHeldError("kernel peer credentials unavailable") from None
    if pid <= 0 or uid != _ATTESTD_UID or gid < 0 or not stat.S_ISSOCK(descriptor.st_mode):
        raise ClientHeldError("privileged attestd peer required")
    if address != str(_ATTESTD_PATH):
        raise ClientHeldError("attestd endpoint differs")
    return pid, uid, gid, descriptor.st_dev, descriptor.st_ino


@dataclass(frozen=True, slots=True, init=False, eq=False, weakref_slot=True)
class AuthenticatedCallFault:
    """One-use local receipt minted only by this module's actual exchange path.

    This is a deny-only process boundary, not cryptographic protection from a
    compromised core Python process, and never an attestation or success result.
    """

    _context: CallContext = field(repr=False)
    _fault: FaultReply
    _peer: tuple[int, int, int, int, int]
    _issuer: "AttestFaultClient" = field(repr=False)
    _consumed: bool = field(repr=False)

    def __init__(self) -> None:
        raise ClientHeldError("an authenticated exchange is required")

    def consume_for(
        self, request: NativeBrainRequest, *, provider_id: ProviderId, account_id: AccountId
    ) -> FaultReply:
        if type(self) is not AuthenticatedCallFault:
            raise ClientHeldError("invalid fault receipt")
        issuer: object = getattr(self, "_issuer", None)
        if type(issuer) is not AttestFaultClient:
            raise ClientHeldError("invalid or uninitialized fault issuer")
        return issuer.consume_fault(self, request, provider_id=provider_id, account_id=account_id)


def _seconds(milliseconds: int | None) -> float:
    if type(milliseconds) is not int or milliseconds <= 0:
        raise ClientHeldError("trusted exchange timeout unavailable")
    try:
        seconds = milliseconds / _MILLISECONDS
    except OverflowError:
        raise ClientHeldError("invalid exchange timeout") from None
    if not math.isfinite(seconds):
        raise ClientHeldError("invalid exchange timeout")
    return seconds


async def _close_writer(writer: asyncio.StreamWriter, seconds: float) -> None:
    closed = False
    try:
        writer.close()
        async with asyncio.timeout(seconds):
            await writer.wait_closed()
        closed = True
    except (OSError, RuntimeError, TimeoutError):
        return
    finally:
        if not closed:
            writer.transport.abort()


class AttestFaultClient:
    """One explicit call/context, one actual connection, no retries/success backend."""

    def __init__(
        self,
        context: CallContext,
        *,
        endpoint: Path | None = None,
        frame_timeout_ms: int | None = None,
    ) -> None:
        if type(context) is not CallContext:
            raise ClientHeldError("explicit call context required")
        if endpoint is not None and type(endpoint) is not type(_ATTESTD_PATH):
            raise ClientHeldError("native endpoint path required")
        self._context = context
        self._endpoint = endpoint
        self._timeout_ms = frame_timeout_ms
        self._used = False
        self._receipts: WeakSet[AuthenticatedCallFault] = WeakSet()

    async def execute(
        self, request: NativeBrainRequest
    ) -> AuthenticatedCallFault | BrainCallResult | attest_output.PreSpawnFault | ProbeOutput:
        context = self._context
        context.require(request)
        if self._used:
            raise ClientHeldError("call context already used")
        if self._endpoint != _ATTESTD_PATH:
            raise ClientHeldError("trusted attestd endpoint unavailable")
        if os.geteuid() != context.runner_uid:
            raise ClientHeldError("runner uid differs from explicit context")
        seconds = _seconds(self._timeout_ms)
        payload = encode_call_payload(context, request)
        self._used = True
        writer: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(seconds):
                reader, writer = await asyncio.open_unix_connection(str(self._endpoint))
                peer = _peer_stamp(writer)
                writer.write(len(payload).to_bytes(_LENGTH_BYTES, "big") + payload)
                await writer.drain()
                length = int.from_bytes(await reader.readexactly(_LENGTH_BYTES), "big")
                if not 0 < length <= MAX_CALL_BYTES:
                    raise ClientHeldError("invalid fault frame length")
                fault = decode_fault_payload(await reader.readexactly(length))
                context.require(request)
                context.require_fault(fault)
                if _peer_stamp(writer) != peer or await reader.read(1) != b"":
                    raise ClientHeldError("fault connection changed or has extra data")
                return self._mint_fault(fault, peer)
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise ClientHeldError("authenticated fault exchange unavailable") from None
        finally:
            if writer is not None:
                await _close_writer(writer, seconds)

    def _mint_fault(
        self, fault: FaultReply, peer: tuple[int, int, int, int, int]
    ) -> AuthenticatedCallFault:
        receipt = object.__new__(AuthenticatedCallFault)
        object.__setattr__(receipt, "_context", self._context)
        object.__setattr__(receipt, "_fault", fault)
        object.__setattr__(receipt, "_peer", peer)
        object.__setattr__(receipt, "_issuer", self)
        object.__setattr__(receipt, "_consumed", False)
        self._receipts.add(receipt)
        return receipt

    def consume_fault(
        self,
        value: AuthenticatedCallFault,
        request: NativeBrainRequest,
        *,
        provider_id: ProviderId,
        account_id: AccountId,
    ) -> FaultReply:
        if type(self) is not AttestFaultClient or type(value) is not AuthenticatedCallFault:
            raise ClientHeldError("invalid fault issuer or receipt")
        receipts: object = getattr(self, "_receipts", None)
        if type(receipts) is not WeakSet or value not in receipts:
            raise ClientHeldError("invalid or consumed fault receipt")
        issuer: object = getattr(value, "_issuer", None)
        consumed: object = getattr(value, "_consumed", None)
        context: object = getattr(value, "_context", None)
        fault: object = getattr(value, "_fault", None)
        peer: object = getattr(value, "_peer", None)
        if (
            issuer is not self
            or type(consumed) is not bool
            or consumed
            or type(context) is not CallContext
            or not _same_identity(context, getattr(self, "_context", None))
            or type(fault) is not FaultReply
            or type(peer) is not tuple
        ):
            raise ClientHeldError("invalid or uninitialized fault receipt")
        try:
            pid, uid, gid, device, inode = peer
        except (ValueError, TypeError):
            raise ClientHeldError("invalid fault peer stamp") from None
        if (
            any(type(item) is not int for item in peer)
            or pid <= 0
            or uid != _ATTESTD_UID
            or gid < 0
            or device < 0
            or inode <= 0
        ):
            raise ClientHeldError("invalid fault peer stamp")
        context.require(request)
        context.require_fault(fault)
        if context.provider_id is not provider_id or context.request.account_id != account_id:
            raise ClientHeldError("fault provider or account differs")
        receipts.remove(value)
        object.__setattr__(value, "_consumed", True)
        return fault


def _reply_type(data: bytes) -> str:
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ClientHeldError("invalid reply JSON") from None
    if type(value) is not dict or type(value.get("type")) is not str:
        raise ClientHeldError("unknown reply type")
    return cast("str", value["type"])


def _discard_descriptors(descriptors: list[int]) -> None:
    for descriptor in descriptors:
        with suppress(OSError):
            os.close(descriptor)


def _discard_ready_reply(future: asyncio.Future[tuple[bytes, list[int], int]]) -> None:
    if future.done() and not future.cancelled() and future.exception() is None:
        _chunk, received, _flags = future.result()
        _discard_descriptors(received)


async def _receive_first(
    writer: asyncio.StreamWriter, seconds: float
) -> tuple[bytes, list[int], int]:
    raw = writer.get_extra_info("socket")
    if raw is None:
        raise ClientHeldError("local reply socket required")
    try:
        duplicate = socket.socket(fileno=os.dup(raw.fileno()))
        duplicate.settimeout(0.0)
    except OSError:
        raise ClientHeldError("reply descriptor duplication failed") from None
    loop = asyncio.get_running_loop()
    future: asyncio.Future[tuple[bytes, list[int], int]] = loop.create_future()

    def ready() -> None:
        if future.done():
            return
        try:
            chunk, descriptors, flags, _ = socket.recv_fds(duplicate, 64 * 1024, 1)
        except (BlockingIOError, InterruptedError):
            return
        except (OSError, AttributeError):
            future.set_exception(ClientHeldError("descriptor receive failed"))
            return
        future.set_result((chunk, descriptors, flags))

    try:
        loop.add_reader(duplicate.fileno(), ready)
    except (OSError, RuntimeError):
        duplicate.close()
        raise ClientHeldError("cannot watch the reply socket") from None
    try:
        async with asyncio.timeout(seconds):
            chunk, descriptors, flags = await future
    except BaseException:
        # A ready callback may already have received SCM_RIGHTS when cancellation
        # wins before the awaiting coroutine resumes. That ownership stays here.
        _discard_ready_reply(future)
        raise
    finally:
        loop.remove_reader(duplicate.fileno())
        duplicate.close()
    if not chunk:
        _discard_descriptors(descriptors)
        raise ClientHeldError("reply ended before its frame")
    if flags & socket.MSG_CTRUNC:
        _discard_descriptors(descriptors)
        raise ClientHeldError("reply descriptor control data was truncated")
    return chunk, descriptors, flags


async def _read_reply(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seconds: float
) -> tuple[bytes, list[int]]:
    cast("_PauseTransport", writer.transport).pause_reading()
    descriptors: list[int] = []
    complete = False
    paused = True
    try:
        first, descriptors, _ = await _receive_first(writer, seconds)
        cast("_PauseTransport", writer.transport).resume_reading()
        paused = False
        frame = first
        if len(frame) < _LENGTH_BYTES:
            frame += await reader.readexactly(_LENGTH_BYTES - len(frame))
        length = int.from_bytes(frame[:_LENGTH_BYTES], "big")
        if not 0 < length <= MAX_CALL_BYTES:
            raise ClientHeldError("invalid reply frame length")
        if len(frame) > length + _LENGTH_BYTES:
            raise ClientHeldError("reply has bytes beyond its frame")
        body = frame[_LENGTH_BYTES:]
        if len(body) < length:
            body += await reader.readexactly(length - len(body))
        complete = True
        return body, descriptors
    finally:
        if not complete:
            _discard_descriptors(descriptors)
        if paused:
            cast("_PauseTransport", writer.transport).resume_reading()


async def _close_exchange(
    writer: asyncio.StreamWriter | None, descriptors: list[int], seconds: float
) -> None:
    _discard_descriptors(descriptors)
    if writer is not None:
        await _close_writer(writer, seconds)


class AttestCallClient(AttestFaultClient):
    """One authenticated CallOutput/CallFault/PreSpawn exchange, never a retry."""

    def __init__(
        self,
        context: CallContext,
        clock: Clock,
        *,
        endpoint: Path | None = None,
        frame_timeout_ms: int | None = None,
        cancel_timeout_ms: int | None = None,
        observed_cli_version: str | None = None,
    ) -> None:
        super().__init__(context, endpoint=endpoint, frame_timeout_ms=frame_timeout_ms)
        self._clock = clock
        self._native_completion: NativeCallCompletionV1 | None = None
        self._completed_result: BrainCallResult | None = None
        self._observed_cli_version = observed_cli_version
        self._cancel_seconds = None if cancel_timeout_ms is None else _seconds(cancel_timeout_ms)

    async def render_local(
        self, request: BrainCallRequest, metadata: InvocationMetadataV2
    ) -> LocalRenderedInputs | attest_output.PreSpawnFault:
        """One render-only sibling on the same authenticated one-frame transport."""
        context = self._context
        context.require(request)
        if (
            self._used
            or self._endpoint != _ATTESTD_PATH
            or os.geteuid() != context.runner_uid
            or context.provider_id is not ProviderId.OLLAMA
            or context.kind is not RunKind.FORECASTER
            or type(request) is not BrainCallRequest
            or type(metadata) is not InvocationMetadataV2
            or metadata.request_sha256 != request_sha256(request)
            or metadata.call_id != context.call_id
            or metadata.runner_uid != context.runner_uid
            or metadata.provider_id is not context.provider_id
            or metadata.expected_charter_sha256 != context.expected_charter_sha256
        ):
            raise ClientHeldError("local render context unavailable")
        seconds = _seconds(self._timeout_ms)
        payload = encode_call_payload(context, request)
        envelope = json.dumps(
            {
                "type": "local.render",
                "version": "1",
                "call": json.loads(payload),
                "account_id": request.account_id,
                "start_nonce": metadata.start_nonce,
                "request_sha256": metadata.request_sha256,
                "dispatch_record_hash": metadata.dispatch_record_hash,
            },
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        if len(envelope) > MAX_CALL_BYTES:
            raise ClientHeldError("local render exceeds transport bound")
        self._used = True
        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        cancelled = False
        try:
            async with asyncio.timeout(seconds):
                reader, writer = await asyncio.open_unix_connection(str(self._endpoint))
                peer = _peer_stamp(writer)
                cast("_PauseTransport", writer.transport).pause_reading()
                writer.write(len(envelope).to_bytes(_LENGTH_BYTES, "big") + envelope)
                await writer.drain()
                body, descriptors = await _read_reply(reader, writer, seconds)
                if descriptors or _peer_stamp(writer) != peer or await reader.read(1) != b"":
                    raise ClientHeldError("local render connection changed or has extra data")
                if _reply_type(body) == "call.refused":
                    refused = attest_output.decode_prespawn(body)
                    context.require_prespawn(refused)
                    return refused
                domain = account_control.AccountOperationClient._native_domain()  # noqa: SLF001 -- Same original native boot/clock-domain reader before HTTP.
                return decode_local_rendered(
                    body,
                    request=request,
                    metadata=metadata,
                    payload=payload,
                    runner_uid=context.runner_uid,
                    now_mono_ns=self._clock.monotonic_ns(),
                    native_domain=domain,
                )
        except asyncio.CancelledError:
            cancelled = True
            raise
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise ClientHeldError("authenticated local render exchange unavailable") from None
        finally:
            cleanup_seconds = (
                self._cancel_seconds if cancelled and self._cancel_seconds is not None else seconds
            )
            await _close_exchange(writer, descriptors, cleanup_seconds)

    @property
    def native_completion(self) -> NativeCallCompletionV1 | None:
        return self._native_completion

    @property
    def completed_result(self) -> BrainCallResult | None:
        return self._completed_result

    async def _retain_exchange(
        self,
        request: NativeBrainRequest,
        payload: bytes,
        seconds: float,
        operation_start: ClockBracketRead | None,
    ) -> BrainCallResult | AuthenticatedCallFault | attest_output.PreSpawnFault | ProbeOutput:
        # The same one exchange has its original configured finite bound. A
        # caller's logical timeout does not close its socket or lose completion.
        operation = asyncio.create_task(
            self._exchange(request, payload, seconds, operation_start=operation_start)
        )
        cancelled: asyncio.CancelledError | None = None
        while not operation.done():
            try:
                await asyncio.shield(operation)
            except asyncio.CancelledError as error:
                if cancelled is None:
                    cancelled = error
            except BaseException:  # noqa: BLE001 -- Re-raised by the same owned task.result below.
                break
        try:
            value = operation.result()
        except BaseException as cleanup:
            if cancelled is not None:
                raise BaseExceptionGroup(
                    "native exchange and caller cancellation", [cancelled, cleanup]
                ) from None
            raise
        if isinstance(value, BrainCallResult):
            self._completed_result = value
        if cancelled is not None:
            raise cancelled
        return value

    def _completion_only_result(
        self,
        request: NativeBrainRequest,
        wrapped: NativeCallOutputCompletionV1,
        operation_start: ClockBracketRead | None,
    ) -> BrainCallResult:
        # These are actual local refusal-classification observations, not a
        # fabricated UTC projection of the Root process's monotonic interval.
        return self._completion_result(
            request,
            wrapped.unavailable_reason,
            wrapped.unavailable_code,
            operation_start,
            completion=wrapped.native_completion,
        )

    def _completion_result(
        self,
        request: NativeBrainRequest,
        reason: BrainReason | None,
        code: str | None,
        operation_start: ClockBracketRead | None,
        *,
        completion: NativeCallCompletionV1 | None = None,
    ) -> BrainCallResult:
        completion = self._native_completion if completion is None else completion
        if completion is None or reason is None or code is None:
            raise ClientHeldError("actual native completion refusal unavailable")
        observed = self._clock.now_utc_ns()
        elapsed = (
            0
            if operation_start is None
            else self._clock.monotonic_ns() - operation_start.monotonic_before_ns
        )
        if elapsed < 0 or self._observed_cli_version is None:
            raise ClientHeldError("actual native completion observation unavailable")
        return BrainCallResult.model_validate(
            {
                "request_id": request.request_id,
                "outcome": CallOutcome.ABSTAIN,
                "reason": reason,
                "detail_code": code,
                "provider_id": self._context.provider_id,
                "account_id": request.account_id,
                "model": request.model_id,
                "model_reported": None,
                "cli_version": self._observed_cli_version,
                "output_json": None,
                "output_sha256": None,
                "started_utc_ns": observed,
                "received_utc_ns": observed,
                "latency_ms": elapsed // 1_000_000,
                "usage": CallUsage(
                    input_tokens=None,
                    cached_input_tokens=None,
                    output_tokens=None,
                    reasoning_tokens=None,
                    cost_usd_estimate=None,
                ),
                "exit_code": completion.exit_code,
                "signal": completion.signal,
                "stderr_sha256": None,
                "quota_until_utc_ns": None,
                "lockdown_ok": True,
                "native_completion": completion,
            },
            strict=True,
        )

    async def execute(
        self, request: NativeBrainRequest
    ) -> BrainCallResult | AuthenticatedCallFault | attest_output.PreSpawnFault | ProbeOutput:
        context = self._context
        context.require(request)
        if self._used:
            raise ClientHeldError("call context already used")
        if self._endpoint != _ATTESTD_PATH:
            raise ClientHeldError("trusted attestd endpoint unavailable")
        if os.geteuid() != context.runner_uid:
            raise ClientHeldError("runner uid differs from explicit context")
        seconds = _seconds(self._timeout_ms)
        payload = encode_call_payload(context, request)
        self._used = True
        operation_start: ClockBracketRead | None = None
        if context.kind not in (RunKind.STATUS, RunKind.VERSION):
            try:
                # BRAIN operation time, before IPC. The helper's raw MONO
                # interval belongs to its own domain and is never UTC here.
                operation_start = ClockBracketRead(
                    monotonic_before_ns=self._clock.monotonic_ns(),
                    host_utc_ns=self._clock.now_utc_ns(),
                    monotonic_after_ns=self._clock.monotonic_ns(),
                )
                if not (
                    0
                    <= operation_start.monotonic_before_ns
                    <= operation_start.monotonic_after_ns
                    <= MAX_INT64
                    and 0 <= operation_start.host_utc_ns <= MAX_INT64
                ):
                    raise ClientHeldError("actual operation start observation unavailable")
            except (OSError, RuntimeError, TypeError, ValueError):
                raise ClientHeldError("actual operation start observation unavailable") from None
        if (
            type(request) is BrainCallRequest
            and request.purpose is CallPurpose.DECISION
            and context.expected_charter_sha256 is not None
        ):
            return await self._retain_exchange(request, payload, seconds, operation_start)
        return await self._exchange(request, payload, seconds, operation_start=operation_start)

    async def execute_probe(
        self, request: NativeBrainRequest
    ) -> ProbeOutput | AuthenticatedCallFault | attest_output.PreSpawnFault:
        if not self._context.probe_only or self._context.kind not in (
            RunKind.STATUS,
            RunKind.VERSION,
        ):
            raise ClientHeldError("explicit STATUS/VERSION probe context required")
        value = await self.execute(request)
        if isinstance(value, ProbeOutput | AuthenticatedCallFault | attest_output.PreSpawnFault):
            return value
        raise ClientHeldError("probe did not return a probe output")

    def _completion_body(
        self,
        request: NativeBrainRequest,
        payload: bytes,
        body: bytes,
        descriptors: list[int],
        operation_start: ClockBracketRead | None,
    ) -> tuple[bytes, NativeCallCompletionV1 | None] | BrainCallResult:
        fields = json.loads(body)
        if not isinstance(fields, dict) or "native_completion" not in fields:
            return body, None
        wrapped = NativeCallOutputCompletionV1.model_validate_json(body, strict=True)
        if (
            canonical_bytes(wrapped.model_dump(mode="python")) != body
            or wrapped.native_completion.call_payload_sha256 != hashlib.sha256(payload).hexdigest()
        ):
            raise ClientHeldError("native completion differs from original payload")
        if type(request) is not BrainCallRequest or request.purpose is not CallPurpose.DECISION:
            raise ClientHeldError("ordinary native completion context required")
        if wrapped.output_document is None:
            if descriptors:
                raise ClientHeldError("completion without output has no descriptor")
            result = self._completion_only_result(request, wrapped, operation_start)
            self._native_completion = wrapped.native_completion
            self._completed_result = result
            return result
        return wrapped.output_document.encode("ascii"), wrapped.native_completion

    def refusal_with_completion(
        self, request: NativeBrainRequest, reason: BrainReason, code: str
    ) -> BrainCallResult:
        return self._completion_result(request, reason, code, None)

    def _output_result(
        self,
        request: NativeBrainRequest,
        body: bytes,
        descriptors: list[int],
        operation_start: ClockBracketRead | None,
        completion: NativeCallCompletionV1 | None,
    ) -> BrainCallResult | ProbeOutput:
        context = self._context
        if len(descriptors) != 1:
            raise ClientHeldError("CallOutput needs one sealed descriptor")
        output = attest_output.decode_output(body)
        self._context.require_output(output)
        self._observed_cli_version = output.cli_version
        try:
            stdout, stderr = attest_output.read_sealed(
                descriptors[0], output.stdout_bytes, output.stderr_bytes
            )
        finally:
            os.close(descriptors[0])
        descriptors.clear()
        # Only a valid original header, bound payload and sealed output handoff
        # can retain the companion through a later normalization refusal.
        self._native_completion = completion
        if context.kind in (RunKind.STATUS, RunKind.VERSION):
            return ProbeOutput(output, stdout, stderr)
        result = result_from_output(
            request,
            output,
            stdout,
            stderr,
            self._clock,
            executed_metadata=context.executed_metadata,
            operation_start=operation_start,
            ordinary_window=context.ordinary_window,
            arming_operation_record_hash=context.arming_operation_record_hash,
            native_completion=completion,
        )
        if self._native_completion is not None:
            result = BrainCallResult.model_validate(
                {**dict(result), "native_completion": self._native_completion}, strict=True
            )
            self._completed_result = result
        return result

    async def _exchange(
        self,
        request: NativeBrainRequest,
        payload: bytes,
        seconds: float,
        *,
        operation_start: ClockBracketRead | None = None,
    ) -> BrainCallResult | AuthenticatedCallFault | attest_output.PreSpawnFault | ProbeOutput:
        context = self._context
        writer: asyncio.StreamWriter | None = None
        descriptors: list[int] = []
        cancelled = False
        try:
            async with asyncio.timeout(seconds):
                reader, writer = await asyncio.open_unix_connection(str(self._endpoint))
                peer = _peer_stamp(writer)
                cast("_PauseTransport", writer.transport).pause_reading()
                writer.write(len(payload).to_bytes(_LENGTH_BYTES, "big") + payload)
                await writer.drain()
                body, descriptors = await _read_reply(reader, writer, seconds)
                if _peer_stamp(writer) != peer or await reader.read(1) != b"":
                    raise ClientHeldError("reply connection changed or has extra data")
                reply_type = _reply_type(body)
                if reply_type == "call.output":
                    decoded = self._completion_body(
                        request, payload, body, descriptors, operation_start
                    )
                    if isinstance(decoded, BrainCallResult):
                        return decoded
                    body, completion = decoded
                    return self._output_result(
                        request, body, descriptors, operation_start, completion
                    )
                if descriptors:
                    raise ClientHeldError("this reply must not carry a descriptor")
                if reply_type == "call.refused":
                    prespawn = attest_output.decode_prespawn(body)
                    context.require_prespawn(prespawn)
                    return prespawn
                if reply_type == "call.fault":
                    fault = decode_fault_payload(body)
                    context.require_fault(fault)
                    return self._mint_fault(fault, peer)
                raise ClientHeldError("unknown reply type")
        except asyncio.CancelledError:
            cancelled = True
            raise
        except (OSError, ValueError, RuntimeError, asyncio.IncompleteReadError, TimeoutError):
            raise ClientHeldError("authenticated call exchange unavailable") from None
        finally:
            cleanup_seconds = (
                self._cancel_seconds if cancelled and self._cancel_seconds is not None else seconds
            )
            await _close_exchange(writer, descriptors, cleanup_seconds)
