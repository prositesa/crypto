"""Closed call.run bodies for attestd (.cache/si-design/PLAN.md 4.7, SI6A; Phase 6).

Brain AMENDMENT 6 makes the runner an untrusted client. The six plan fields are the body of
call.run, not an attest frame. system_text is an untrusted role card, never the charter core.
The future server must fetch that core itself. No adapter invents episode_id or kind from the
older BrainCallRequest, which has neither. The existing SAFE_BOX AttestFrame stays unchanged.

Only syntax/profile binding is implemented here. Peer credentials must come from an actual
authenticated transport; passing an integer to this pure function is not authentication.

P78-2 R1: ``kind`` is either one of the seven attested ``wire.CallKind`` values (unchanged) or a
non-attested ``RunKind`` (FORECASTER, ADVISOR, PROBE, STATUS, VERSION). Only an attested kind can
ever produce an attest frame. P78-2 R3 (G3 placement S2): the body may carry ``schema_id`` and the
schema bytes as ``schema_json``; ``bind_call`` admits only the ids the trusted table lists for the
kind, and attestd later binds the sha256 of exactly those bytes into what it attests.
"""

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Literal, cast

from trader_safebox import wire
from trader_safebox.attestd.account_protocol import (
    AccountOperationLookup,
    AccountOperationRequest,
    AccountProtocolError,
    decode_lookup,
)
from trader_safebox.attestd.account_protocol import (
    decode_request as decode_account_operation,
)
from trader_safebox.attestd.signin import (
    RelayEvent,
    RelayReason,
    RelayState,
    SignInError,
    identifier,
)
from trader_safebox.attestd.spawn_profile import (
    SCHEMA_ID,
    LaunchProfile,
    ProfileTable,
    RunKind,
)
from trader_safebox.attestd.status_protocol import (
    AccountStatusRequestV1,
    StatusProtocolError,
    decode_status_request,
)

if TYPE_CHECKING:
    from trader_safebox.attestd.local_render_protocol import LocalRenderRequestV1

MAX_CALL_BYTES: Final = 512 * 1024
MAX_SYSTEM_BYTES: Final = 32 * 1024
MAX_USER_BYTES: Final = 96 * 1024
MAX_SCHEMA_BYTES: Final = 32 * 1024
MAX_TOKEN_BYTES: Final = 128
MAX_ROLE_BYTES: Final = 64
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ROLE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_FIELDS: Final = frozenset({"call_id", "episode_id", "kind", "role", "model", "body"})
_V2_FIELDS: Final = _FIELDS | {"version", "expected_charter_sha256"}
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_BODY_FIELDS: Final = frozenset({"system_text", "user_text"})
_SCHEMA_FIELDS: Final = frozenset({"schema_id", "schema_json"})
MAX_SCHEMA_DEPTH: Final = 32
"""The L0 strict-JSON nesting bound (canonical_json.MAX_NESTING); B2 schemas nest at most 9."""
_JSON_STRING: Final = re.compile(r'"(?:[^"\\]++|\\.)*+"', re.DOTALL)
_NOT_A_BRACKET: Final = re.compile(r"[^\[\]{}]")
_RUN_KIND_ROLES: Final = {
    RunKind.FORECASTER: frozenset({"FORECASTER", "SCREENER"}),
    RunKind.ADVISOR: frozenset({"PORTFOLIO"}),
}
"""Roles a non-attested answer kind may carry: brain.forecast.v1 roles, and the one
brain.advisor.v1 role that is not an attested kind. An attested role never runs unattested."""

type CallRunKind = wire.CallKind | RunKind


class ProtocolError(ValueError):
    """A call has no supported, closed form; error text never echoes its body."""


def is_attested(kind: object) -> bool:
    """True only for a native ``wire.CallKind`` member (SI 4.7: the seven attested kinds)."""
    return type(kind) is wire.CallKind


def validate_episode_id(
    value: object, kind: CallRunKind, *, arming_operation_record_hash: str | None = None
) -> None:
    """A cycle/probe has no invented discussion episode; every attested call has one."""
    if arming_operation_record_hash is not None:
        if (
            value is not None
            or kind not in (wire.CallKind.RISK, wire.CallKind.ARMING)
            or _SHA256.fullmatch(arming_operation_record_hash) is None
        ):
            raise ProtocolError("closed ARMING operation required")
        return
    if (
        value is None
        and type(kind) is RunKind
        and kind in (RunKind.FORECASTER, RunKind.PROBE, RunKind.STATUS, RunKind.VERSION)
    ):
        return
    _token(value)


def _kind(value: object) -> CallRunKind:
    """Decode a kind name; an attested name always decodes to ``wire.CallKind``."""
    if type(value) is not str:
        raise ProtocolError("unknown call kind")
    for vocabulary in (wire.CallKind, RunKind):
        try:
            return vocabulary(value)
        except ValueError:
            continue
    raise ProtocolError("unknown call kind")


def _check_kind_role(kind: object, role: str) -> None:
    if type(kind) is not wire.CallKind and type(kind) is not RunKind:
        raise ProtocolError("invalid kind or role")
    if _ROLE.fullmatch(_text(role, MAX_ROLE_BYTES)) is None:
        raise ProtocolError("invalid kind or role")
    allowed = _RUN_KIND_ROLES.get(kind) if type(kind) is RunKind else None
    if allowed is not None and role not in allowed:
        raise ProtocolError("role is not admitted for this run kind")


def _nesting_depth(text: str) -> int:
    """Deepest bracket nesting outside strings, linear and without recursion (before parsing)."""
    depth = deepest = 0
    for char in _NOT_A_BRACKET.sub("", _JSON_STRING.sub("", text)):
        depth += 1 if char in "[{" else -1
        deepest = max(deepest, depth)
    return deepest


def _schema_json(value: object) -> str:
    """One strict JSON object as ASCII text: no duplicate key, no NaN, nothing after it."""
    text = _text(value, MAX_SCHEMA_BYTES)
    if not text.isascii():
        raise ProtocolError("schema text must be ASCII")
    if _nesting_depth(text) > MAX_SCHEMA_DEPTH:
        raise ProtocolError("schema nesting exceeds its bound")
    try:
        parsed: object = json.loads(text, object_pairs_hook=_pairs, parse_constant=_no_number)
    except (ValueError, RecursionError):
        raise ProtocolError("invalid schema JSON") from None
    if type(parsed) is not dict:
        raise ProtocolError("schema is not a JSON object")
    return text


def _text(value: object, limit: int, *, empty: bool = False) -> str:
    if type(value) is not str or "\x00" in value or (not value and not empty):
        raise ProtocolError("invalid text")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError:
        raise ProtocolError("invalid UTF-8 text") from None
    if size > limit:
        raise ProtocolError("text exceeds its byte bound")
    return value


def _token(value: object) -> str:
    text = _text(value, MAX_TOKEN_BYTES)
    if _TOKEN.fullmatch(text) is None:
        raise ProtocolError("invalid identifier")
    return text


@dataclass(frozen=True, slots=True)
class CallBody:
    """Core-supplied text only, with the existing B2 text bounds and an optional schema.

    ``schema_id`` and ``schema_json`` travel together or not at all (S2). The schema bytes are
    untrusted data: attestd admits the id only through its own table and never reads authority
    from the schema (sbox's decoder validates a FINAL answer at registration, BR-AUTH).
    """

    system_text: str
    user_text: str
    schema_id: str | None = None
    schema_json: str | None = None

    def __post_init__(self) -> None:
        _text(self.system_text, MAX_SYSTEM_BYTES, empty=True)
        _text(self.user_text, MAX_USER_BYTES)
        if (self.schema_id is None) != (self.schema_json is None):
            raise ProtocolError("schema id and schema bytes travel together")
        if self.schema_id is not None:
            if SCHEMA_ID.fullmatch(_text(self.schema_id, MAX_TOKEN_BYTES)) is None:
                raise ProtocolError("invalid schema id")
            _schema_json(self.schema_json)


@dataclass(frozen=True, slots=True)
class _CallFields:
    """Shared DATA validation for the unchanged six SI4.7 call fields."""

    call_id: str
    episode_id: str | None
    kind: CallRunKind
    role: str
    model: str
    body: CallBody

    def __post_init__(self) -> None:
        _token(self.call_id)
        validate_episode_id(
            self.episode_id,
            self.kind,
            arming_operation_record_hash=getattr(self, "arming_operation_record_hash", None),
        )
        _token(self.model)
        _check_kind_role(self.kind, self.role)
        if type(self.body) is not CallBody:
            raise ProtocolError("invalid body type")
        self.body.__post_init__()

    @property
    def attested(self) -> bool:
        """Whether this call may ever produce an attest frame (never for a ``RunKind``)."""
        return is_attested(self.kind)


@dataclass(frozen=True, slots=True)
class CallRun(_CallFields):
    """The original six-field call.run; its canonical bytes remain unchanged."""


@dataclass(frozen=True, slots=True)
class CallRunV2(_CallFields):
    """A decision bound to Core's original charter digest, not charter authority."""

    expected_charter_sha256: str
    version: Literal["2"] = "2"
    arming_operation_record_hash: str | None = None

    def __post_init__(self) -> None:
        _CallFields.__post_init__(self)
        if self.arming_operation_record_hash is not None and (
            (self.kind.value, self.role, self.body.schema_id)
            not in (("RISK", "RISK", "brain.advisor.v1"), ("ARMING", "FINAL", "arming.v1"))
        ):
            raise ProtocolError("closed ARMING stage differs")
        if type(self.version) is not str or self.version != "2":
            raise ProtocolError("native call version2 required")
        if (
            type(self.expected_charter_sha256) is not str
            or _SHA256.fullmatch(self.expected_charter_sha256) is None
        ):
            raise ProtocolError("invalid expected charter digest")
        if type(self.kind) is RunKind and self.kind not in (RunKind.FORECASTER, RunKind.ADVISOR):
            raise ProtocolError("version2 requires a decision kind")


type NativeCallRun = CallRun | CallRunV2


@dataclass(frozen=True, slots=True)
class BoundCall:
    """Validated input bound to table metadata, not a result or an attestation."""

    profile: LaunchProfile
    request: NativeCallRun


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ProtocolError("duplicate field")
        result[name] = value
    return result


def _no_number(_value: str) -> object:
    raise ProtocolError("numbers are not call text")


def _fields(value: object, names: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != names:
        raise ProtocolError("missing or unknown field")
    return cast("dict[str, object]", value)


def _body_fields(value: object) -> dict[str, object]:
    """The two text fields, or the two text fields plus both schema fields; nothing else."""
    if type(value) is dict and set(value) == _BODY_FIELDS | _SCHEMA_FIELDS:
        return cast("dict[str, object]", value)
    return _fields(value, _BODY_FIELDS)


def _body_value(body: CallBody) -> dict[str, str]:
    value = {"system_text": body.system_text, "user_text": body.user_text}
    if body.schema_id is not None and body.schema_json is not None:
        value["schema_id"] = body.schema_id
        value["schema_json"] = body.schema_json
    return value


def encode_call(request: NativeCallRun) -> bytes:
    """Write one canonical call body; revalidate frozen objects before use."""
    if type(request) not in (CallRun, CallRunV2):
        raise ProtocolError("invalid request type")
    request.__post_init__()
    value = {
        "call_id": request.call_id,
        "episode_id": request.episode_id,
        "kind": request.kind.value,
        "role": request.role,
        "model": request.model,
        "body": _body_value(request.body),
    }
    if isinstance(request, CallRunV2):
        value["version"] = request.version
        value["expected_charter_sha256"] = request.expected_charter_sha256
        if request.arming_operation_record_hash is not None:
            value["arming_operation_record_hash"] = request.arming_operation_record_hash
    encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(encoded) > MAX_CALL_BYTES:
        raise ProtocolError("call exceeds its byte bound")
    return encoded


def decode_call(data: bytes) -> NativeCallRun:
    """Read canonical strict UTF-8 with no duplicate/unknown fields or coercion."""
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise ProtocolError("invalid call bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_int=_no_number,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ProtocolError("invalid call JSON") from None
    versioned = type(value) is dict and "version" in value
    arming = type(value) is dict and "arming_operation_record_hash" in value
    row = _fields(
        value,
        (_V2_FIELDS | {"arming_operation_record_hash"})
        if arming
        else (_V2_FIELDS if versioned else _FIELDS),
    )
    if arming and not versioned:
        raise ProtocolError("ARMING requires the original version2 call")
    body = _body_fields(row["body"])
    kind = _kind(_token(row["kind"]))
    schema_id = body.get("schema_id")
    schema_json = body.get("schema_json")
    fields = (
        _token(row["call_id"]),
        None if row["episode_id"] is None else _token(row["episode_id"]),
        kind,
        _text(row["role"], MAX_ROLE_BYTES),
        _token(row["model"]),
        CallBody(
            _text(body["system_text"], MAX_SYSTEM_BYTES, empty=True),
            _text(body["user_text"], MAX_USER_BYTES),
            None if schema_id is None else _text(schema_id, MAX_TOKEN_BYTES),
            None if schema_json is None else _schema_json(schema_json),
        ),
    )
    request: NativeCallRun
    if versioned:
        if type(row["version"]) is not str or row["version"] != "2":
            raise ProtocolError("native call version2 required")
        request = CallRunV2(
            *fields,
            expected_charter_sha256=_text(row["expected_charter_sha256"], 64),
            arming_operation_record_hash=(
                _text(row["arming_operation_record_hash"], 64) if arming else None
            ),
        )
    else:
        request = CallRun(*fields)
    if encode_call(request) != data:
        raise ProtocolError("call is not canonical")
    return request


def bind_call(request: NativeCallRun, *, peer_uid: int, profiles: ProfileTable) -> BoundCall:
    """Bind an admitted profile to an externally authenticated runner identity.

    A schema id must be listed for the call's kind in the trusted table (S2); a STATUS or
    VERSION call needs the profile's frozen command row, never a caller-supplied argv.
    """
    encode_call(request)
    profile = profiles.for_peer(peer_uid)
    profile.check_model(request.model)
    schema_id = request.body.schema_id
    if schema_id is not None and schema_id not in profiles.allowed_schemas(request.kind.value):
        raise ProtocolError("schema id is not listed for this call kind")
    if type(request.kind) is RunKind and request.kind in (RunKind.STATUS, RunKind.VERSION):
        profile.frozen_command(request.kind.value)
    return BoundCall(profile, request)


# CallFault v1 is our deny-only IPC, not a vendor event or an AttestFrame.
_FAULT_FIELDS: Final = frozenset(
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
_FAULT_TYPE: Final = "call.fault"
_FAULT_VERSION: Final = "1"


class CallFaultCode(StrEnum):
    """A fixed local denial, with no caller-selected tools or answer fields."""

    TOOL_EVENT = "TOOL_EVENT"


@dataclass(frozen=True, slots=True)
class CallFault:
    """Untrusted codec data until authenticated and matched to a pending call.

    This record never grants authority and contains no CLI version, timestamp,
    answer or attestation. The SAFE_BOX producer derives identity from BoundCall.
    """

    provider_id: str
    runner_uid: int
    call_id: str
    episode_id: str | None
    kind: wire.CallKind
    role: str
    model: str
    code: CallFaultCode

    arming_operation_record_hash: str | None = None

    def __post_init__(self) -> None:
        validate_episode_id(
            self.episode_id,
            self.kind,
            arming_operation_record_hash=self.arming_operation_record_hash,
        )
        if self.arming_operation_record_hash is not None and (
            (self.kind.value, self.role) not in (("RISK", "RISK"), ("ARMING", "FINAL"))
        ):
            raise ProtocolError("closed ARMING fault differs")
        for value in (self.provider_id, self.call_id, self.model):
            _token(value)
        _fault_uid(self.runner_uid)
        if (
            type(self.kind) is not wire.CallKind
            or _ROLE.fullmatch(_text(self.role, MAX_ROLE_BYTES)) is None
            or type(self.code) is not CallFaultCode
            or self.code is not CallFaultCode.TOOL_EVENT
        ):
            raise ProtocolError("invalid fault identity or code")


def _fault_uid(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ProtocolError("invalid fault peer uid")
    return value


def fault_for_call(call: BoundCall) -> CallFault:
    """Pure identity projection, not proof that a tool event was observed."""
    if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
        raise ProtocolError("invalid bound call")
    encode_call(call.request)
    call.profile.check_model(call.request.model)
    kind = call.request.kind
    episode_id = call.request.episode_id
    operation = (
        call.request.arming_operation_record_hash if isinstance(call.request, CallRunV2) else None
    )
    if not isinstance(kind, wire.CallKind) or (episode_id is None and operation is None):
        raise ProtocolError("a tool fault v1 names an attested kind with its episode only")
    return CallFault(
        call.profile.provider,
        call.profile.runner_uid,
        call.request.call_id,
        episode_id,
        kind,
        call.request.role,
        call.request.model,
        CallFaultCode.TOOL_EVENT,
        arming_operation_record_hash=operation,
    )


def encode_fault(fault: CallFault) -> bytes:
    """Canonical negative-only reply under the existing transport byte bound."""
    if type(fault) is not CallFault:
        raise ProtocolError("invalid fault type")
    fault.__post_init__()
    value = {
        "type": _FAULT_TYPE,
        "version": _FAULT_VERSION,
        "provider_id": fault.provider_id,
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
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(data) > MAX_CALL_BYTES:
        raise ProtocolError("fault exceeds transport bound")
    return data


def decode_fault(data: bytes) -> CallFault:
    """A strict byte decoder; its output alone has no peer authenticity."""
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise ProtocolError("invalid fault bytes")
    try:
        value: object = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ProtocolError("invalid fault JSON") from None
    fields = (
        _FAULT_FIELDS | {"arming_operation_record_hash"}
        if isinstance(value, dict) and "arming_operation_record_hash" in value
        else _FAULT_FIELDS
    )
    row = _fields(value, fields)
    if row["type"] != _FAULT_TYPE or row["version"] != _FAULT_VERSION:
        raise ProtocolError("unknown fault protocol")
    try:
        kind = wire.CallKind(_token(row["kind"]))
        code = CallFaultCode(_token(row["code"]))
    except ValueError:
        raise ProtocolError("unknown fault kind or code") from None
    fault = CallFault(
        _token(row["provider_id"]),
        _fault_uid(row["runner_uid"]),
        _token(row["call_id"]),
        None if row["episode_id"] is None else _token(row["episode_id"]),
        kind,
        _text(row["role"], MAX_ROLE_BYTES),
        _token(row["model"]),
        code,
        arming_operation_record_hash=(
            _text(row["arming_operation_record_hash"], 64)
            if "arming_operation_record_hash" in row
            else None
        ),
    )
    if encode_fault(fault) != data:
        raise ProtocolError("fault is not canonical")
    return fault


MAX_SIGNIN_BYTES: Final = 8 * 1024
_PASTED_CODE: Final = re.compile(r"[\x21-\x7e]{8,2048}")
_RELAY_FIELDS: Final = frozenset(
    {"type", "version", "session_id", "state", "url", "needs_paste", "user_code", "reason"}
)


@dataclass(frozen=True, slots=True)
class SignInStart:
    account_id: str

    def __post_init__(self) -> None:
        identifier(self.account_id)


@dataclass(frozen=True, slots=True)
class SignInCode:
    session_id: str
    code: str = field(repr=False)

    def __post_init__(self) -> None:
        identifier(self.session_id)
        if type(self.code) is not str or _PASTED_CODE.fullmatch(self.code) is None:
            raise ProtocolError("invalid sign-in code")


@dataclass(frozen=True, slots=True)
class SignInCancel:
    session_id: str

    def __post_init__(self) -> None:
        identifier(self.session_id)


type SignInRequest = SignInStart | SignInCode | SignInCancel
type AttestRequest = (
    NativeCallRun
    | SignInRequest
    | AccountStatusRequestV1
    | AccountOperationRequest
    | AccountOperationLookup
    | LocalRenderRequestV1
)


def _signin_json(value: dict[str, object]) -> bytes:
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(data) > MAX_SIGNIN_BYTES:
        raise ProtocolError("sign-in frame exceeds its bound")
    return data


def encode_signin(value: SignInRequest) -> bytes:
    """Closed request envelope; no provider/argv/path/env/uid/authority is caller selectable."""
    if type(value) not in (SignInStart, SignInCode, SignInCancel):
        raise ProtocolError("invalid sign-in request")
    value.__post_init__()
    if isinstance(value, SignInStart):
        row: dict[str, object] = {"type": "signin.start", "account_id": value.account_id}
    elif isinstance(value, SignInCode):
        row = {"type": "signin.code", "session_id": value.session_id, "code": value.code}
    else:
        row = {"type": "signin.cancel", "session_id": value.session_id}
    return _signin_json(row)


def _signin_value(data: bytes) -> object:
    if type(data) is not bytes or not data or len(data) > MAX_SIGNIN_BYTES:
        raise ProtocolError("invalid sign-in bytes")
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_int=_no_number,
            parse_float=_no_number,
            parse_constant=_no_number,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ProtocolError("invalid sign-in JSON") from None


def decode_signin(data: bytes) -> SignInRequest:
    """The code remains transient SAFE_BOX input; errors and repr never echo it."""
    row = _signin_value(data)
    if type(row) is not dict:
        raise ProtocolError("invalid sign-in envelope")
    try:
        verb = row.get("type")
        if verb == "signin.start":
            fields = _fields(row, frozenset({"type", "account_id"}))
            value: SignInRequest = SignInStart(identifier(fields["account_id"]))
        elif verb == "signin.code":
            fields = _fields(row, frozenset({"type", "session_id", "code"}))
            value = SignInCode(identifier(fields["session_id"]), _text(fields["code"], 2048))
        elif verb == "signin.cancel":
            fields = _fields(row, frozenset({"type", "session_id"}))
            value = SignInCancel(identifier(fields["session_id"]))
        else:
            raise ProtocolError("unknown sign-in verb")
        if encode_signin(value) != data:
            raise ProtocolError("sign-in frame is not canonical")
    except SignInError:
        raise ProtocolError("invalid sign-in identity") from None
    return value


def decode_request(data: bytes) -> AttestRequest:
    """Preserve exact call.run/R7 bytes; STATUS is a separate strict local type."""
    if type(data) is not bytes or not data or len(data) > MAX_CALL_BYTES:
        raise ProtocolError("invalid request bytes")
    # A STATUS discriminator never falls back to a legacy call/sign-in parser.
    try:
        marker: object = json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        marker = None
    if type(marker) is dict and marker.get("format") == "account.operation.lookup.v1":
        try:
            return decode_lookup(data)
        except (AccountProtocolError, TypeError):
            raise ProtocolError("invalid account metadata request") from None
    if type(marker) is dict and "account_operation_version" in marker:
        try:
            return decode_account_operation(data)
        except (AccountProtocolError, TypeError):
            raise ProtocolError("invalid account operation request") from None
    if type(marker) is dict and marker.get("type") == "account.status":
        try:
            return decode_status_request(data)
        except StatusProtocolError:
            raise ProtocolError("invalid STATUS request") from None
    if type(marker) is dict and marker.get("type") == "local.render":
        from trader_safebox.attestd.local_render_protocol import decode_local_render  # noqa: PLC0415 -- Leaf imports the original call codec; defer until it is defined.

        try:
            return decode_local_render(data)
        except (ValueError, TypeError):
            raise ProtocolError("invalid local render request") from None
    # Decode the ordinary call first. A sign-in never silently falls back to a call or uses
    # extra JSON fields to select a second authority path.
    try:
        return decode_call(data)
    except ProtocolError:
        return decode_signin(data)


def encode_relay(event: RelayEvent) -> bytes:
    if type(event) is not RelayEvent:
        raise ProtocolError("invalid relay event")
    event.__post_init__()
    return _signin_json(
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
    row = _fields(_signin_value(data), _RELAY_FIELDS)
    if row["type"] != "signin.event" or row["version"] != "1":
        raise ProtocolError("unknown relay version")
    try:
        event = RelayEvent(
            identifier(row["session_id"]),
            RelayState(_text(row["state"], MAX_TOKEN_BYTES)),
            cast("str | None", row["url"]),
            cast("bool", row["needs_paste"]),
            cast("str | None", row["user_code"]),
            None if row["reason"] is None else RelayReason(_text(row["reason"], MAX_TOKEN_BYTES)),
        )
    except (SignInError, ValueError, TypeError):
        raise ProtocolError("invalid relay fields") from None
    if encode_relay(event) != data:
        raise ProtocolError("relay event is not canonical")
    return event
