"""C5 private Core configuration IPC; pure data, never peer/authentication authority.

Shares core.sock's existing length cap/framing. The listener must authenticate
actual portal uid1002 before decoding or replying to these private verbs.
No token/prompt/endpoint has a field. B7 account and sign-in actions are separate
private version2 messages. Only ``AdminSignInCodeV2`` carries the pasted code, out of
repr and validation errors, for Core's memory-only relay to the runner PTY; the
journal keeps its length only. Unsupported owner capabilities remain explicit
refusals; health_wire and the runner v1 codec stay unchanged.
"""

from types import MappingProxyType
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

from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_ids import MAX_INT64, AccountId, Sha256Hex, SignInSessionId
from trader_domain.brain_portal_view import (
    BrainPortalView,
    DiscussionRead,
    PortalDiscussionView,
    PortalLastState,
    PortalRead,
    PortalSignIn,
)
from trader_domain.brain_records import AdminVerb, DeviceId, SwitchReason
from trader_domain.brain_wire import SIGNIN_FINAL_STATES, PasteCode, SignInState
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
ACTION_VERBS: Final = (
    AdminVerb.ACCOUNT_ADD,
    AdminVerb.ACCOUNT_ACTIVATE,
    AdminVerb.ACCOUNT_REMOVE,
    AdminVerb.ACCOUNT_SIGNOUT,
    AdminVerb.SIGNIN_START,
    AdminVerb.SIGNIN_CANCEL,
)
"""B7 account/sign-in actions; ``brain.signin.code`` has its own message, settings verbs theirs."""
_ACTION_FIELDS: Final = MappingProxyType(
    {
        AdminVerb.ACCOUNT_ADD: frozenset({"plan"}),
        AdminVerb.ACCOUNT_ACTIVATE: frozenset({"account_id", "switch_reason"}),
        AdminVerb.ACCOUNT_REMOVE: frozenset({"account_id"}),
        AdminVerb.ACCOUNT_SIGNOUT: frozenset({"account_id"}),
        AdminVerb.SIGNIN_START: frozenset({"account_id"}),
        AdminVerb.SIGNIN_CANCEL: frozenset({"session_id"}),
    }
)
RefusalCodeV1 = Literal[
    "CAPABILITY_UNAVAILABLE",
    "STALE_SETTINGS",
    "SETTINGS_REFUSED",
    "PENDING_OR_BROKEN",
    "CALLS_BUSY",
]
RefusalCodeV2 = Literal[
    "CAPABILITY_UNAVAILABLE",
    "STALE_SETTINGS",
    "SETTINGS_REFUSED",
    "PENDING_OR_BROKEN",
    "CALLS_BUSY",
    "TERMS_RECORD_REQUIRED",
    "MODEL_REQUIRED",
    "ACCOUNT_REFUSED",
    "SWITCH_TOO_SOON",
    "RUNNER_UNAVAILABLE",
    "SIGNIN_REFUSED",
]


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
    code: RefusalCodeV1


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
    storage_revision: Literal[1, 2, 3]
    settings_revision: Literal[2, 3] = 2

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
    code: RefusalCodeV2


class AdminActionV2(_Wire):
    """One HUMAN account or sign-in action; Core mints account and sign-in session ids."""

    v: Literal[2]
    request_id: _RequestId
    verb: AdminVerb
    device_id: DeviceId
    provider_id: ProviderId
    account_id: AccountId | None
    plan: VendorPlan | None
    switch_reason: SwitchReason | None
    session_id: SignInSessionId | None

    @model_validator(mode="after")
    def fields_of_verb(self) -> Self:
        given = frozenset(
            name
            for name in ("account_id", "plan", "switch_reason", "session_id")
            if getattr(self, name) is not None
        )
        if given != _ACTION_FIELDS.get(self.verb):
            raise ValueError("action fields do not match the verb")
        return self


class AdminSignInCodeV2(_Wire):
    """``brain.signin.code``: the pasted code for Core's memory-only relay, never stored."""

    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        revalidate_instances="always",
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )
    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.signin.code"]
    device_id: DeviceId
    provider_id: ProviderId
    session_id: SignInSessionId
    code: PasteCode


class AdminActionStateV2(_Wire):
    """An applied, or C13-deferred, action after its durable BRAIN_ADMIN record."""

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.action"]
    action: AdminVerb
    state: Literal["APPLIED", "DEFERRED"]
    journal_hash: Sha256Hex
    accounts_sha256: Sha256Hex
    provider_id: ProviderId
    account_id: AccountId | None
    session_id: SignInSessionId | None
    effective_utc_ns: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)] | None

    @model_validator(mode="after")
    def deferred_switch_only(self) -> Self:
        if self.action not in {*ACTION_VERBS, AdminVerb.SIGNIN_CODE}:
            raise ValueError("not an account or sign-in action")
        if self.state == "DEFERRED" and self.action not in {
            AdminVerb.ACCOUNT_ACTIVATE,
            AdminVerb.ACCOUNT_SIGNOUT,
            AdminVerb.ACCOUNT_REMOVE,
        }:
            raise ValueError("only an account switch or physical account operation can be deferred")
        return self


class AdminPortalReadV2(_Wire):
    """Private display selection DATA; the actual IPC listener authenticates the caller."""

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.status"]
    projection: Literal["private-portal/v1"]
    query: PortalRead = Field(repr=False)


def _check_portal_scope(query: PortalRead, view: BrainPortalView) -> None:
    ids = tuple(row.account_id for row in view.accounts)
    if (
        view.provider_id is not query.provider_id
        or ids != tuple(sorted(ids))
        or len(ids) > query.page_size
        or (
            query.expected_journal_tip is not None
            and view.journal_tip != query.expected_journal_tip
        )
        or (
            query.expected_settings_generation is not None
            and view.settings.generation != query.expected_settings_generation
        )
        or (
            query.account_id is not None
            and (ids != (query.account_id,) or view.next_after_account_id is not None)
        )
        or (
            query.after_account_id is not None and any(row <= query.after_account_id for row in ids)
        )
        or (view.next_after_account_id is not None and len(ids) != query.page_size)
        or (query.session_id is None and view.signin is not None)
        or (
            query.session_id is not None
            and (
                view.signin is None
                or view.signin.session_id != query.session_id
                or view.signin.account_id != query.account_id
            )
        )
    ):
        raise ValueError("PRIVATE_PROJECTION_SCOPE_REFUSED")


class AdminPortalStateV2(_Wire):
    """One original query echo and its coherent private display, never general SSE."""

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.reply"]
    projection: Literal["private-portal/v1"]
    query: PortalRead = Field(repr=False)
    view: BrainPortalView = Field(repr=False)

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        _check_portal_scope(self.query, self.view)
        return self


class AdminPortalSnapshotReadV2(_Wire):
    """Explicit additive projection; legacy private-portal/v1 remains unchanged."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.status"]
    projection: Literal["private-portal/v2"]
    query: PortalRead = Field(repr=False)


class AdminPortalSnapshotStateV2(_Wire):
    """One coherent original view and its provider-wide historical state."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.reply"]
    projection: Literal["private-portal/v2"]
    query: PortalRead = Field(repr=False)
    view: BrainPortalView = Field(repr=False)
    provider_state: PortalLastState | None = Field(repr=False)

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        _check_portal_scope(self.query, self.view)
        return self


class AdminDiscussionReadV2(_Wire):
    """New-only private history selector; generic legacy reads stay unsupported."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.discussion"]
    projection: Literal["private-discussion/v1"]
    query: DiscussionRead = Field(repr=False)


class AdminDiscussionStateV2(_Wire):
    """A source-ordered bounded prefix view with its exact original query."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.reply"]
    projection: Literal["private-discussion/v1"]
    query: DiscussionRead = Field(repr=False)
    view: PortalDiscussionView = Field(repr=False)

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        if len(self.view.rows) > self.query.limit:
            raise ValueError("PRIVATE_DISCUSSION_SCOPE_REFUSED")
        return self


class DiscussionFrameSizeError(WireError):
    """Only a valid new history response exceeded the original scalar payload cap."""


class AdminSignInSubscribeV2(_Wire):
    """One current Claude sign-in watch, authenticated by the original native portal UID."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.stream"]
    projection: Literal["private-signin/v1"]
    provider_id: Literal[ProviderId.CLAUDE_CLI]
    account_id: AccountId = Field(repr=False)
    session_id: SignInSessionId = Field(repr=False)


class AdminSignInEventV2(_Wire):
    """Scoped latest-state notification, never a replay queue or readiness grant."""

    model_config = ConfigDict(hide_input_in_errors=True)

    v: Literal[2]
    request_id: _RequestId
    verb: Literal["brain.signin.view"]
    projection: Literal["private-signin/v1"]
    provider_id: Literal[ProviderId.CLAUDE_CLI]
    account_id: AccountId = Field(repr=False)
    session_id: SignInSessionId = Field(repr=False)
    sequence: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    as_of_utc_ns: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    code_submissions: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    signin: PortalSignIn | None = Field(repr=False)
    terminal: StrictBool

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        signin = self.signin
        if (signin is None and not self.terminal) or (
            signin is not None
            and (
                signin.provider_id is not self.provider_id
                or signin.account_id != self.account_id
                or signin.session_id != self.session_id
                or self.terminal != (signin.state in SIGNIN_FINAL_STATES)
                or (
                    signin.state is not SignInState.WAITING_USER
                    and (
                        signin.url is not None or signin.user_code is not None or signin.needs_paste
                    )
                )
            )
        ):
            raise ValueError("PRIVATE_SIGNIN_STREAM_SCOPE_REFUSED")
        return self


AdminRequest = (
    AdminRead
    | AdminWrite
    | AdminReadV2
    | AdminWriteV2
    | AdminActionV2
    | AdminSignInCodeV2
    | AdminPortalReadV2
    | AdminPortalSnapshotReadV2
    | AdminSignInSubscribeV2
    | AdminDiscussionReadV2
)
AdminReply = (
    AdminState
    | AdminRefused
    | AdminStateV2
    | AdminRefusedV2
    | AdminActionStateV2
    | AdminPortalStateV2
    | AdminPortalSnapshotStateV2
    | AdminSignInEventV2
    | AdminDiscussionStateV2
)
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


def _private_pack(value: _Wire) -> bytes:
    # Only the new family contains JSON dates; legacy _pack remains byte-exact.
    if type(value) not in (
        AdminPortalReadV2,
        AdminPortalStateV2,
        AdminPortalSnapshotReadV2,
        AdminPortalSnapshotStateV2,
        AdminSignInSubscribeV2,
        AdminSignInEventV2,
        AdminDiscussionReadV2,
        AdminDiscussionStateV2,
    ):
        return _pack(value)
    payload = canonical_bytes(value.model_dump(mode="json", warnings="error"))
    if type(value) is AdminDiscussionStateV2 and len(payload) > MAX_FRAME_BYTES:
        raise DiscussionFrameSizeError("private discussion frame size refused")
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
        return _private_pack(adapter.validate_python(fresh, strict=True))
    except DiscussionFrameSizeError:
        raise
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
        if _private_pack(value) != frame:
            raise WireError("noncanonical fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid message") from None
    return value


def encode_request(value: AdminRequest) -> bytes:
    return _encode(
        value,
        _REQUEST,
        (
            AdminRead,
            AdminWrite,
            AdminReadV2,
            AdminWriteV2,
            AdminActionV2,
            AdminSignInCodeV2,
            AdminPortalReadV2,
            AdminPortalSnapshotReadV2,
            AdminSignInSubscribeV2,
            AdminDiscussionReadV2,
        ),
    )


def decode_request(frame: bytes) -> AdminRequest:
    return _decode(frame, _REQUEST)


def encode_reply(value: AdminReply) -> bytes:
    return _encode(
        value,
        _REPLY,
        (
            AdminState,
            AdminRefused,
            AdminStateV2,
            AdminRefusedV2,
            AdminActionStateV2,
            AdminPortalStateV2,
            AdminPortalSnapshotStateV2,
            AdminSignInEventV2,
            AdminDiscussionStateV2,
        ),
    )


def decode_reply(frame: bytes) -> AdminReply:
    return _decode(frame, _REPLY)
