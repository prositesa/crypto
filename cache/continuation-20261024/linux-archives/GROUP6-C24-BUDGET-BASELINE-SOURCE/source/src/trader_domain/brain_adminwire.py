"""C5 private Core configuration IPC; pure data, never peer/authentication authority.

Shares core.sock's existing length cap/framing. The listener must authenticate
actual portal uid1002 before decoding or replying to these private verbs.
No sign-in code/token/prompt/endpoint has a field. Unsupported owner capabilities
remain explicit refusals; health_wire and the runner v1 codec stay unchanged.
"""

from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_ids import MAX_INT64, Sha256Hex
from trader_domain.brain_records import AdminVerb, DeviceId
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length

MAX_SETTING_TEXT: Final = 128
READ_VERBS: Final = (
    "brain.status",
    "brain.stream",
    "brain.scoreboard",
    "brain.calibration",
    "brain.log",
    "brain.discussion",
)
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_SettingName = Annotated[
    str,
    StringConstraints(strict=True, max_length=128, pattern=r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+$"),
]
SettingValue = StrictBool | StrictInt | StrictStr | None

SettingTextV2 = Annotated[StrictStr, StringConstraints(max_length=128)]
SettingIntV2 = Annotated[StrictInt, Field(ge=-MAX_INT64, le=MAX_INT64)]
SettingValueV2 = (
    SettingValue
    | Annotated[tuple[SettingTextV2, ...], Field(max_length=8)]
    | Annotated[tuple[SettingIntV2, ...], Field(max_length=8)]
)
PRIVATE_ADMIN_READER_REVISION: Final = 2


class _Wire(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("v", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value not in {1, 2}:
            raise ValueError("native private version one or two required")
        return value


class SettingChange(_Wire):
    key: _SettingName
    value: SettingValue

    @field_validator("value")
    @classmethod
    def bounded_value(cls, value: SettingValue) -> SettingValue:
        if type(value) is int and not -MAX_INT64 <= value <= MAX_INT64:
            raise ValueError("integer bound")
        if type(value) is str and len(value) > MAX_SETTING_TEXT:
            raise ValueError("text bound")
        return value


class AdminRead(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal[
        "brain.status",
        "brain.stream",
        "brain.scoreboard",
        "brain.calibration",
        "brain.log",
        "brain.discussion",
    ]


class AdminWrite(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: AdminVerb
    device_id: DeviceId
    provider_id: ProviderId | None
    if_settings_sha256: Sha256Hex
    changes: Annotated[tuple[SettingChange, ...], Field(max_length=64)]

    @model_validator(mode="after")
    def unique_changes(self) -> Self:
        if len({row.key for row in self.changes}) != len(self.changes):
            raise ValueError("duplicate setting")
        return self


class AdminState(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["brain.reply"]
    state: Literal["CURRENT", "APPLIED"]
    generation: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    settings_sha256: Sha256Hex
    journal_hash: Sha256Hex
    values: Annotated[tuple[SettingChange, ...], Field(max_length=128)]
    dispatch_capability: Literal["UNVERIFIED"]


class AdminRefused(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["brain.refused"]
    code: Literal[
        "CAPABILITY_UNAVAILABLE",
        "STALE_SETTINGS",
        "SETTINGS_REFUSED",
        "PENDING_OR_BROKEN",
        "CALLS_BUSY",
    ]


class SettingChangeV2(_Wire):
    key: _SettingName
    value: SettingValueV2

    @field_validator("value")
    @classmethod
    def bounded_value(cls, value: SettingValueV2) -> SettingValueV2:
        if type(value) is int and (not -MAX_INT64 <= value <= MAX_INT64):
            raise ValueError("integer bound")
        if type(value) is str and len(value) > MAX_SETTING_TEXT:
            raise ValueError("text bound")
        return value


class AdminReadV2(_Wire):
    v: Literal[2]
    request_id: _RequestId
    verb: Literal[
        "brain.status",
        "brain.stream",
        "brain.scoreboard",
        "brain.calibration",
        "brain.log",
        "brain.discussion",
    ]


class AdminWriteV2(_Wire):
    v: Literal[2]
    request_id: _RequestId
    verb: AdminVerb
    device_id: DeviceId
    provider_id: ProviderId | None
    if_settings_sha256: Sha256Hex
    changes: Annotated[tuple[SettingChangeV2, ...], Field(max_length=64)]

    @model_validator(mode="after")
    def unique_changes(self) -> Self:
        if len({row.key for row in self.changes}) != len(self.changes):
            raise ValueError("duplicate setting")
        return self


class AdminStateV2(_Wire):
    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.reply"]
    state: Literal["CURRENT", "APPLIED"]
    generation: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    settings_sha256: Sha256Hex
    journal_hash: Sha256Hex
    values: Annotated[tuple[SettingChangeV2, ...], Field(max_length=128)]
    dispatch_capability: Literal["UNVERIFIED"]
    storage_revision: Literal[1, 2]
    settings_revision: Literal[2] = 2

    @field_validator("storage_revision", "settings_revision", mode="before")
    @classmethod
    def native_revision(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("native revision required")
        return value


class AdminRefusedV2(_Wire):
    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.refused"]
    code: Literal[
        "CAPABILITY_UNAVAILABLE",
        "STALE_SETTINGS",
        "SETTINGS_REFUSED",
        "PENDING_OR_BROKEN",
        "CALLS_BUSY",
    ]


AdminRequest = AdminRead | AdminWrite | AdminReadV2 | AdminWriteV2
AdminReply = AdminState | AdminRefused | AdminStateV2 | AdminRefusedV2
_REQUEST: Final[TypeAdapter[AdminRequest]] = TypeAdapter(AdminRequest)
_REPLY: Final[TypeAdapter[AdminReply]] = TypeAdapter(AdminReply)


def is_brain_frame(frame: bytes) -> bool:
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid message") from None
    return (
        type(value) is dict
        and type(value.get("verb")) is str
        and value["verb"].startswith("brain.")
    )


def _pack(value: _Wire) -> bytes:
    payload = canonical_bytes(value.model_dump(mode="python"))
    if not 0 < len(payload) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def _encode[T: _Wire](
    value: T, adapter: TypeAdapter[T], native_types: tuple[type[_Wire], ...]
) -> bytes:
    try:
        if type(value) not in native_types:
            raise WireError("native message required")
        fresh = {name: getattr(value, name) for name in type(value).model_fields}
        return _pack(adapter.validate_python(fresh, strict=True))
    except (CanonicalJsonError, ValidationError, ValueError, TypeError, AttributeError):
        raise WireError("invalid message") from None


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    payload = frame[FRAME_HEADER_BYTES:]
    if len(payload) != size:
        raise WireError("frame length differs")
    try:
        if canonical_bytes(loads_strict(payload)) != payload:
            raise WireError("noncanonical frame")
        value = adapter.validate_json(payload, strict=True)
        if _pack(value) != frame:
            raise WireError("noncanonical fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid message") from None
    return value


def encode_request(value: AdminRequest) -> bytes:
    return _encode(value, _REQUEST, (AdminRead, AdminWrite, AdminReadV2, AdminWriteV2))


def decode_request(frame: bytes) -> AdminRequest:
    return _decode(frame, _REQUEST)


def encode_reply(value: AdminReply) -> bytes:
    return _encode(value, _REPLY, (AdminState, AdminRefused, AdminStateV2, AdminRefusedV2))


def decode_reply(frame: bytes) -> AdminReply:
    return _decode(frame, _REPLY)
