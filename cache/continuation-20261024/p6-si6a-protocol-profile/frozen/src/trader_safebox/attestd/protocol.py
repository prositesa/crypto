"""Closed call.run bodies for attestd (.cache/si-design/PLAN.md 4.7, SI6A; Phase 6).

Brain AMENDMENT 6 makes the runner an untrusted client. The six plan fields are the body of
call.run, not an attest frame. system_text is an untrusted role card, never the charter core.
The future server must fetch that core itself. No adapter invents episode_id or kind from the
older BrainCallRequest, which has neither. The existing SAFE_BOX AttestFrame stays unchanged.

Only syntax/profile binding is implemented here. Peer credentials must come from an actual
authenticated transport; passing an integer to this pure function is not authentication.
"""

import json
import re
from dataclasses import dataclass
from typing import Final, cast

from trader_safebox import wire
from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileTable

MAX_CALL_BYTES: Final = 512 * 1024
MAX_SYSTEM_BYTES: Final = 32 * 1024
MAX_USER_BYTES: Final = 96 * 1024
MAX_TOKEN_BYTES: Final = 128
MAX_ROLE_BYTES: Final = 64
_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_ROLE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_FIELDS: Final = frozenset({"call_id", "episode_id", "kind", "role", "model", "body"})
_BODY_FIELDS: Final = frozenset({"system_text", "user_text"})


class ProtocolError(ValueError):
    """A call has no supported, closed form; error text never echoes its body."""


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
    """Core-supplied text only, with the existing B2 text bounds."""

    system_text: str
    user_text: str

    def __post_init__(self) -> None:
        _text(self.system_text, MAX_SYSTEM_BYTES, empty=True)
        _text(self.user_text, MAX_USER_BYTES)


@dataclass(frozen=True, slots=True)
class CallRun:
    """The six fields of SI4.7 call.run; no command, provider or authority override."""

    call_id: str
    episode_id: str
    kind: wire.CallKind
    role: str
    model: str
    body: CallBody

    def __post_init__(self) -> None:
        _token(self.call_id)
        _token(self.episode_id)
        _token(self.model)
        if (
            type(self.kind) is not wire.CallKind
            or _ROLE.fullmatch(_text(self.role, MAX_ROLE_BYTES)) is None
        ):
            raise ProtocolError("invalid kind or role")
        if type(self.body) is not CallBody:
            raise ProtocolError("invalid body type")
        self.body.__post_init__()


@dataclass(frozen=True, slots=True)
class BoundCall:
    """Validated input bound to table metadata, not a result or an attestation."""

    profile: LaunchProfile
    request: CallRun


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


def encode_call(request: CallRun) -> bytes:
    """Write one canonical call body; revalidate frozen objects before use."""
    if type(request) is not CallRun:
        raise ProtocolError("invalid request type")
    request.__post_init__()
    value = {
        "call_id": request.call_id,
        "episode_id": request.episode_id,
        "kind": request.kind.value,
        "role": request.role,
        "model": request.model,
        "body": {"system_text": request.body.system_text, "user_text": request.body.user_text},
    }
    encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(encoded) > MAX_CALL_BYTES:
        raise ProtocolError("call exceeds its byte bound")
    return encoded


def decode_call(data: bytes) -> CallRun:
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
    row = _fields(value, _FIELDS)
    body = _fields(row["body"], _BODY_FIELDS)
    try:
        kind = wire.CallKind(_token(row["kind"]))
    except ValueError:
        raise ProtocolError("unknown call kind") from None
    request = CallRun(
        _token(row["call_id"]),
        _token(row["episode_id"]),
        kind,
        _text(row["role"], MAX_ROLE_BYTES),
        _token(row["model"]),
        CallBody(
            _text(body["system_text"], MAX_SYSTEM_BYTES, empty=True),
            _text(body["user_text"], MAX_USER_BYTES),
        ),
    )
    if encode_call(request) != data:
        raise ProtocolError("call is not canonical")
    return request


def bind_call(request: CallRun, *, peer_uid: int, profiles: ProfileTable) -> BoundCall:
    """Bind an admitted profile to an externally authenticated runner identity."""
    encode_call(request)
    profile = profiles.for_peer(peer_uid)
    profile.check_model(request.model)
    return BoundCall(profile, request)
