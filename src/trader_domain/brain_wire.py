"""The link between core and the brain runners: messages, reasons and the frame codec (L0).

"What exactly may cross ``brain.sock``, in which direction, and in which bytes?" Core listens on
one pathname socket; each provider's runner connects as a client (brain plan C2, section 5.3).
This module is the whole vocabulary of that link and nothing else: it opens no socket, reads no
clock and starts no process (the server is task B7, the runner task B6).

Frames (brain plan section 5.3): a 4-byte big-endian length, then the canonical JSON
(``canonical_json``) of ``{"body": {...}, "v": 1, "verb": "..."}``. At most ``MAX_FRAME_BYTES``
(512 KiB) of payload per frame; ``MAX_FRAMES_PER_SECOND`` per runner is enforced by the server.
``decode_frame`` refuses, with a ``FrameFault``: a payload over the cap (judged from the header,
before anything is read or parsed), a length that does not match, bytes that are not strict JSON
(a float, NaN, a duplicate key, a byte order mark, too deep), a payload or a body that is not an
object, an envelope with a missing or extra key, a version other than 1, a verb that is unknown or
that does not travel in the direction the caller accepts, a body its model refuses, and a frame
that is not byte-for-byte what ``encode_frame`` writes for the decoded message (so there is one
spelling of every message, and a hash of a frame is a hash of its meaning).

Verbs (brain plan section 5.3, pinned by tests/unit/brain/test_wire.py):

* runner to core (``LINK_VERBS_TO_CORE``): ``hello``, ``call.result``, ``signin.event``,
  ``status.report``, ``install.event``;
* core to runner (``LINK_VERBS_TO_RUNNER``): ``call.request``, ``call.cancel``, ``signin.start``,
  ``signin.code``, ``signin.cancel``, ``signout``, ``account.check``, ``probe.canary``.

During B6 startup only, authenticated core uid1001 acknowledges the runner by echoing its exact
canonical HELLO on the same connection. The client decodes only HELLO for that handshake, checks
all four RunnerHello fields, then admits the application verbs above. A later HELLO is refused;
no application frame or CLI call is allowed before acknowledgement. The application-direction
tables remain disjoint (brain plan 5.3, B6 acknowledgement clarification 2026-10-26).

No verb starts a cycle, touches configuration, the vault, a limit, GO LIVE or another provider.

Messages are frozen, strict pydantic models with no unknown field and no default: every field is
written on every frame (fail closed: a field a sender forgot is a refusal, never a silent default).
Money is a ``Decimal`` that travels as canonical text (``cost_usd_estimate``, GL 0.5). Texts are
capped in UTF-8 bytes, hold no NUL and must be Unicode. ``BrainCallResult`` is consistent by
construction: OK carries the answer, its SHA-256 and a clean lockdown; ABSTAIN carries a
``BrainReason`` and NO answer (an ABSTAIN is never mapped to an answer, brain plan section 6).

``BrainReason`` is the closed ``PROV.*`` set of reasons a call can end with (brain plan task B1).
Each reason has a ``state_effect``, what core's provider book does with it (task B7), and an
``ntc_name``, the M§55 no-trade code it stands for: ``AI_UNAVAILABLE`` or ``MALFORMED_AI_RESPONSE``
(GLOSSARY 2.12), kept as text until the Phase 4 code enum exists (task B16 swaps it in).

Owner document: the brain plan of 2026-10-15, task B1 (wire), sections 5.2 (invocation and
    lockdown), 5.3 (the link) and 6 (fail closed), C2 (core is the server), C22 (no invented
    decision), C24 (no retry); GLOSSARY.md 0.5 (decimal strings) and 2.12 (NTC codes);
    master-prompt M§55 (NO_TRADE codes) and M§80 (provider states).
Filled in: the early brain (brain plan task B1, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness, no process.
"""

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self, cast
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from trader_domain.brain_catalog import UID_OF, ProviderId, Role
from trader_domain.brain_catalog import CallPurpose as CallPurpose  # noqa: PLC0414 -- Public compatibility reexport.
from trader_domain.brain_ids import (
    MAX_INT64,
    AccountId,
    CycleId,
    EpisodeId,
    ManagementPackRef,
    ManagementReviewId,
    ModelId,
    PackRef,
    RequestId,
    Sha256Hex,
    SignInSessionId,
    pack_ref_of,
)
from trader_domain.brain_ids import SchemaId as SchemaId  # noqa: PLC0414 -- Public compatibility reexport.
from trader_domain.brain_ids import UtcNs as UtcNs  # noqa: PLC0414 -- Public compatibility reexport.
from trader_domain.brain_invocation import (
    CALL_EXPORT_MAX_LIFETIME_NS,
    INVOCATION_ROLES,
    PROBE_INVOCATION_KINDS,
    InvocationKind,
    OriginalCallWindowV1,
    invocation_id_of,
    invocation_schema_allowed,
)
from trader_domain.brain_management import ManagementScopeV1
from trader_domain.brain_work import DispatchBindingV2, DispatchId
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    loads_strict,
)
from trader_domain.exchange_models import to_decimal

WIRE_VERSION: Final = 1
"""The ``v`` of every frame (brain plan section 5.3: "versioned (v: 1)")."""
MAX_ACCOUNT_STATUS_BYTES: Final = 8 * 1024
"""The canonical body cap for the closed post-sign-in STATUS operation metadata."""
FRAME_HEADER_BYTES: Final = 4
"""Brain plan section 5.3: a 4-byte big-endian length before every payload."""
MAX_FRAME_BYTES: Final = 512 * 1024
"""Brain plan section 5.3: at most 512 KiB per frame (the payload after the header)."""
MAX_FRAMES_PER_SECOND: Final = 10
"""Brain plan section 5.3: at most 10 frames per second per runner (enforced by the server)."""
MAX_SYSTEM_TEXT_BYTES: Final = 32 * 1024
"""Brain plan task B1: ``system_text`` <= 32 KiB (UTF-8 bytes)."""
MAX_USER_TEXT_BYTES: Final = 96 * 1024
"""Brain plan task B1: ``user_text`` <= 96 KiB (UTF-8 bytes)."""
MAX_OUTPUT_JSON_BYTES: Final = 64 * 1024
"""Brain plan section 5.2: the final JSON text of an answer is capped at 64 KiB."""
MAX_URL_CHARS: Final = 2048
"""Engineering bound, no document id: the longest sign-in URL relayed to the portal."""
PASTE_CODE_MIN_CHARS: Final = 8
PASTE_CODE_MAX_CHARS: Final = 2048
"""Brain plan task B6: a pasted sign-in code is printable ASCII 0x21-0x7E, 8 to 2048 characters."""
MAX_EXIT_CODE: Final = 255
"""POSIX: an exit status is one byte."""
MAX_SIGNAL: Final = 64
"""Linux: signal numbers run from 1 to 64 (real-time signals included)."""

NTC_AI_UNAVAILABLE: Final = "AI_UNAVAILABLE"
"""GLOSSARY 2.12 ``NTC.AI_UNAVAILABLE`` (the name, until the Phase 4 enum exists)."""
NTC_MALFORMED_AI_RESPONSE: Final = "MALFORMED_AI_RESPONSE"
"""GLOSSARY 2.12 ``NTC.MALFORMED_AI_RESPONSE`` (the name, until the Phase 4 enum exists)."""

_NUL: Final = "\x00"
_HTTPS: Final = "https"
_ENVELOPE_KEYS: Final = frozenset({"v", "verb", "body"})


# --- vocabularies -------------------------------------------------------------------------------


class StateEffect(StrEnum):
    """What core's provider book does when a call ends with a reason (task B7 applies it)."""

    NONE = "NONE"
    """No change: the call was refused or dropped for a reason that says nothing about the
    provider's health (already disabled, our own pacing, a busy slot, a cancel, a bad answer)."""
    FAULT = "FAULT"
    """One more consecutive fault; three give ERROR with a cooldown of 15 min up to 1 h (B7)."""
    QUOTA = "QUOTA"
    """The account parks in QUOTA until ``quota_until_utc_ns`` (or a backoff when unknown)."""
    SIGN_IN_NEEDED = "SIGN_IN_NEEDED"
    """The account needs the user to sign in again from the portal."""
    DISABLE = "DISABLE"
    """DISABLED until a person acts (lockdown, blocked account, version, auth method, model,
    sandbox, terms)."""


class BrainReason(StrEnum):
    """Why a call did not give a usable answer: the closed ``PROV.*`` set (brain plan B1)."""

    DISABLED = "PROV.DISABLED"
    TERMS_BLOCKED = "PROV.TERMS_BLOCKED"
    NOT_SIGNED_IN = "PROV.NOT_SIGNED_IN"
    SIGN_IN_IN_PROGRESS = "PROV.SIGN_IN_IN_PROGRESS"
    AUTH_METHOD_REFUSED = "PROV.AUTH_METHOD_REFUSED"
    ACCOUNT_BLOCKED = "PROV.ACCOUNT_BLOCKED"
    QUOTA_EXHAUSTED = "PROV.QUOTA_EXHAUSTED"
    PACING_DEFERRED = "PROV.PACING_DEFERRED"
    SLOT_BUSY = "PROV.SLOT_BUSY"
    SERVER_THROTTLED = "PROV.SERVER_THROTTLED"
    OVERLOADED = "PROV.OVERLOADED"
    TIMEOUT = "PROV.TIMEOUT"
    CANCELLED = "PROV.CANCELLED"
    SPAWN_FAILED = "PROV.SPAWN_FAILED"
    VERSION_MISMATCH = "PROV.VERSION_MISMATCH"
    MODEL_REJECTED = "PROV.MODEL_REJECTED"
    SANDBOX_UNAVAILABLE = "PROV.SANDBOX_UNAVAILABLE"
    NETWORK_UNREACHABLE = "PROV.NETWORK_UNREACHABLE"
    RESOURCE_LIMIT = "PROV.RESOURCE_LIMIT"
    DEADLINE_TOO_SHORT = "PROV.DEADLINE_TOO_SHORT"
    CLI_ERROR = "PROV.CLI_ERROR"
    LOCKDOWN_VIOLATION = "PROV.LOCKDOWN_VIOLATION"
    OUTPUT_TOO_LARGE = "PROV.OUTPUT_TOO_LARGE"
    INVALID_OUTPUT = "PROV.INVALID_OUTPUT"
    AMBIGUOUS_OUTPUT = "PROV.AMBIGUOUS_OUTPUT"
    UNGROUNDED_OUTPUT = "PROV.UNGROUNDED_OUTPUT"
    STALE_RESPONSE = "PROV.STALE_RESPONSE"
    SECRET_IN_PROMPT = "PROV.SECRET_IN_PROMPT"  # noqa: S105 - a reason code, not a secret
    PROMPT_TOO_LARGE = "PROV.PROMPT_TOO_LARGE"
    LATE = "PROV.LATE"

    @property
    def state_effect(self) -> StateEffect:
        """What the provider book does with this reason (``REASON_EFFECTS``)."""
        return REASON_EFFECTS[self]

    @property
    def ntc_name(self) -> str:
        """The no-trade code this reason stands for: AI_UNAVAILABLE or MALFORMED_AI_RESPONSE."""
        return REASON_NTC_NAMES[self]


_R = BrainReason
_E = StateEffect

REASON_EFFECTS: Final[Mapping[BrainReason, StateEffect]] = MappingProxyType(
    {
        _R.DISABLED: _E.NONE,
        _R.TERMS_BLOCKED: _E.DISABLE,
        _R.NOT_SIGNED_IN: _E.SIGN_IN_NEEDED,
        _R.SIGN_IN_IN_PROGRESS: _E.NONE,
        _R.AUTH_METHOD_REFUSED: _E.DISABLE,
        _R.ACCOUNT_BLOCKED: _E.DISABLE,
        _R.QUOTA_EXHAUSTED: _E.QUOTA,
        _R.PACING_DEFERRED: _E.NONE,
        _R.SLOT_BUSY: _E.NONE,
        # A server throttle is never a QUOTA (mutation M31): it counts as a transient fault.
        _R.SERVER_THROTTLED: _E.FAULT,
        _R.OVERLOADED: _E.FAULT,
        _R.TIMEOUT: _E.FAULT,
        _R.CANCELLED: _E.NONE,
        _R.SPAWN_FAILED: _E.FAULT,
        _R.VERSION_MISMATCH: _E.DISABLE,
        _R.MODEL_REJECTED: _E.DISABLE,
        # Brain plan C14: the sandbox is never widened; the provider stays disabled.
        _R.SANDBOX_UNAVAILABLE: _E.DISABLE,
        _R.NETWORK_UNREACHABLE: _E.FAULT,
        _R.RESOURCE_LIMIT: _E.FAULT,
        _R.DEADLINE_TOO_SHORT: _E.NONE,
        _R.CLI_ERROR: _E.FAULT,
        # Brain plan section 5.2: a tool event kills the call, DISABLED until a human acknowledges.
        _R.LOCKDOWN_VIOLATION: _E.DISABLE,
        _R.OUTPUT_TOO_LARGE: _E.NONE,
        _R.INVALID_OUTPUT: _E.NONE,
        _R.AMBIGUOUS_OUTPUT: _E.NONE,
        _R.UNGROUNDED_OUTPUT: _E.NONE,
        _R.STALE_RESPONSE: _E.NONE,
        _R.SECRET_IN_PROMPT: _E.NONE,
        _R.PROMPT_TOO_LARGE: _E.NONE,
        _R.LATE: _E.NONE,
    }
)
"""The ``state_effect`` of every reason; a reason without a row is a test failure."""

# An answer arrived but cannot be used: MALFORMED_AI_RESPONSE. Everything else means no usable
# answer exists for this call at all: AI_UNAVAILABLE (GLOSSARY 2.12, AI_FAILURE, PROVIDER_FAILURE).
_MALFORMED: Final = frozenset(
    {
        _R.OUTPUT_TOO_LARGE,
        _R.INVALID_OUTPUT,
        _R.AMBIGUOUS_OUTPUT,
        _R.UNGROUNDED_OUTPUT,
        _R.STALE_RESPONSE,
    }
)
REASON_NTC_NAMES: Final[Mapping[BrainReason, str]] = MappingProxyType(
    {
        reason: NTC_MALFORMED_AI_RESPONSE if reason in _MALFORMED else NTC_AI_UNAVAILABLE
        for reason in BrainReason
    }
)
"""The ``ntc_name`` of every reason."""


class CallOutcome(StrEnum):
    """How a call ended: an answer to check (OK) or none (ABSTAIN, always with a reason)."""

    OK = "OK"
    ABSTAIN = "ABSTAIN"


class SignInState(StrEnum):
    """The states of one sign-in session relayed to the portal (brain plan task B1)."""

    STARTING = "STARTING"
    WAITING_USER = "WAITING_USER"
    CODE_SUBMITTED = "CODE_SUBMITTED"
    VERIFYING = "VERIFYING"
    DONE_OK = "DONE_OK"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


SIGNIN_FINAL_STATES: Final = frozenset(
    {SignInState.DONE_OK, SignInState.FAILED, SignInState.EXPIRED, SignInState.CANCELLED}
)
"""A session in one of these states is over: it relays no URL and no code any more."""


class LinkVerb(StrEnum):
    """Every verb of the link (brain plan section 5.3). Nothing else crosses ``brain.sock``."""

    HELLO = "hello"
    CALL_RESULT = "call.result"
    SIGNIN_EVENT = "signin.event"
    STATUS_REPORT = "status.report"
    INSTALL_EVENT = "install.event"
    CALL_REQUEST = "call.request"
    CALL_CANCEL = "call.cancel"
    SIGNIN_START = "signin.start"
    SIGNIN_CODE = "signin.code"
    SIGNIN_CANCEL = "signin.cancel"
    SIGNOUT = "signout"
    ACCOUNT_CHECK = "account.check"
    PROBE_CANARY = "probe.canary"
    CALL_INVOKE = "call.invoke.v1"
    CALL_INVOKE_V2 = "call.invoke.v2"
    WORK_INVOKE_V2 = "work.invoke.v2"
    WORK_RESULT_V2 = "work.result.v2"
    WORK_CANCEL_V2 = "work.cancel.v2"


LINK_VERBS_TO_CORE: Final = frozenset(
    {
        LinkVerb.HELLO,
        LinkVerb.CALL_RESULT,
        LinkVerb.WORK_RESULT_V2,
        LinkVerb.SIGNIN_EVENT,
        LinkVerb.STATUS_REPORT,
        LinkVerb.INSTALL_EVENT,
    }
)
"""The verbs a runner sends and core accepts."""
LINK_VERBS_TO_RUNNER: Final = frozenset(
    {
        LinkVerb.CALL_REQUEST,
        LinkVerb.CALL_CANCEL,
        LinkVerb.SIGNIN_START,
        LinkVerb.SIGNIN_CODE,
        LinkVerb.SIGNIN_CANCEL,
        LinkVerb.SIGNOUT,
        LinkVerb.ACCOUNT_CHECK,
        LinkVerb.PROBE_CANARY,
        LinkVerb.CALL_INVOKE,
        LinkVerb.CALL_INVOKE_V2,
        LinkVerb.WORK_INVOKE_V2,
        LinkVerb.WORK_CANCEL_V2,
    }
)
"""The verbs core sends and a runner accepts."""


# --- field types --------------------------------------------------------------------------------


def _utf8_capped(limit: int, *, non_empty: bool) -> Callable[[str], str]:
    def check(value: str) -> str:
        try:
            size = len(value.encode("utf-8"))
        except UnicodeEncodeError:
            raise ValueError("the text is not Unicode (a lone surrogate)") from None
        if _NUL in value:
            raise ValueError("a NUL character is refused")
        if size > limit:
            raise ValueError(f"longer than {limit} bytes in UTF-8")
        if non_empty and not value:
            raise ValueError("must not be empty")
        return value

    return check


def _wire_decimal(value: object) -> Decimal:
    """A Decimal (built in code) or its text (from a frame); never a JSON number (GL 0.5)."""
    if not isinstance(value, Decimal | str):
        raise PydanticCustomError(
            "decimal_text_only", "an amount travels as decimal text, never as a JSON number"
        )
    return to_decimal(value)


def _https_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != _HTTPS or not parts.hostname:
        raise ValueError("a sign-in URL must be https with a host")
    return value


Count = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
WireCode = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
"""A short machine code (``S02``, ``exit:1``, ``claude.ai``): never free text, never output."""
VersionText = Annotated[StrictStr, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,39}$")]
"""A CLI version as the CLI prints it: ``2.1.292``, ``rust-v0.162.1``."""
StartNonce = Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{32}$")]
"""128 bits in lower-case hex, drawn by the runner at start (it is not an id)."""
SystemText = Annotated[
    StrictStr, AfterValidator(_utf8_capped(MAX_SYSTEM_TEXT_BYTES, non_empty=False))
]
UserText = Annotated[StrictStr, AfterValidator(_utf8_capped(MAX_USER_TEXT_BYTES, non_empty=True))]
OutputJson = Annotated[
    StrictStr, AfterValidator(_utf8_capped(MAX_OUTPUT_JSON_BYTES, non_empty=True))
]
UsdEstimate = Annotated[Decimal, BeforeValidator(_wire_decimal), Field(ge=0, allow_inf_nan=False)]
"""A cost estimate in USD as the CLI reports it: money, so Decimal (GL 0.5)."""
ExitCode = Annotated[StrictInt, Field(ge=0, le=MAX_EXIT_CODE)]
SignalNumber = Annotated[StrictInt, Field(ge=1, le=MAX_SIGNAL)]
SignInUrl = Annotated[
    StrictStr,
    Field(pattern=rf"^[\x21-\x7e]{{1,{MAX_URL_CHARS}}}$"),
    AfterValidator(_https_url),
]
"""Printable ASCII without white space, https with a host. The host allow-list is the provider
spec's (tasks B5 to B7); core checks it again before the portal shows the URL."""
DeviceCode = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9-]{4,32}$")]
PasteCode = Annotated[
    StrictStr,
    Field(pattern=rf"^[\x21-\x7e]{{{PASTE_CODE_MIN_CHARS},{PASTE_CODE_MAX_CHARS}}}$", repr=False),
]


class WireModel(BaseModel):
    """Base of every link message: frozen, strict, no unknown field, inputs kept out of errors."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


# --- runner to core ------------------------------------------------------------------------------


class RunnerHello(WireModel):
    """``hello``: the first frame of a runner; core then checks the uid it sees (SO_PEERCRED)."""

    provider_id: ProviderId
    cli_version: VersionText
    tree_sha256: Sha256Hex
    start_nonce: StartNonce


class CallUsage(WireModel):
    """What the CLI reported about one call; every value may be unknown (``None``)."""

    input_tokens: Count | None
    cached_input_tokens: Count | None
    output_tokens: Count | None
    reasoning_tokens: Count | None
    cost_usd_estimate: UsdEstimate | None


_WAIT_SIGNAL_MASK = 0x7F
_WAIT_SIGNAL_STATUS_MAX = 0xFF
_WAIT_EXIT_SHIFT = 8


class NativeCallCompletionV1(WireModel):
    """Original IMAGE terminal DATA after its owned close succeeded.

    Actual authenticated transport and the original durable INV/Dispatch/Plan
    are required. These fields and hashes alone prove no physical retirement.
    Reasons and waitpid bounds are the existing helper terminal vocabulary.
    """

    call_payload_sha256: Sha256Hex
    reason: Literal[
        "EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"
    ]
    wait_status: Annotated[StrictInt, Field(ge=0, le=65535)]
    peak_rss_bytes: Count
    exit_code: ExitCode | None
    signal: SignalNumber | None

    @model_validator(mode="after")
    def _terminal(self) -> Self:
        status = self.wait_status
        expected: tuple[int | None, int | None]
        if status & _WAIT_SIGNAL_MASK == 0:
            expected = (status >> _WAIT_EXIT_SHIFT, None)
        elif status <= _WAIT_SIGNAL_STATUS_MAX and 1 <= status & _WAIT_SIGNAL_MASK <= MAX_SIGNAL:
            expected = (None, status & _WAIT_SIGNAL_MASK)
        else:
            raise ValueError("native wait status is not terminal")
        if (self.exit_code, self.signal) != expected:
            raise ValueError("native terminal status differs from its exit")
        return self


class NativeCallOutputCompletionV1(WireModel):
    """Bounded completion companion on the SAME original framed call reply."""

    type: Literal["call.output"] = "call.output"
    version: Literal["1"] = "1"
    native_completion: NativeCallCompletionV1
    output_document: Annotated[StrictStr, Field(max_length=MAX_FRAME_BYTES)] | None
    output_sha256: Sha256Hex | None
    unavailable_reason: (
        Literal[BrainReason.SANDBOX_UNAVAILABLE, BrainReason.CLI_ERROR, BrainReason.CANCELLED]
        | None
    )
    unavailable_code: Literal["native_output_unavailable", "attestation_unacknowledged"] | None

    @model_validator(mode="after")
    def _output(self) -> Self:
        document = self.output_document
        if document is None:
            if self.output_sha256 is not None or self.unavailable_reason is None:
                raise ValueError("completion without output keeps its actual refusal")
            if self.unavailable_code is None:
                raise ValueError("completion without output keeps its refusal code")
        elif (
            not document.isascii()
            or self.output_sha256 != hashlib.sha256(document.encode("ascii")).hexdigest()
            or self.unavailable_reason is not None
            or self.unavailable_code is not None
        ):
            raise ValueError("completion output document binding differs")
        return self


class BrainCallResult(WireModel):
    """``call.result``: how one call ended. The runner never retries (brain plan C24)."""

    request_id: RequestId
    outcome: CallOutcome
    reason: BrainReason | None
    detail_code: WireCode | None
    provider_id: ProviderId
    account_id: AccountId
    model: ModelId
    model_reported: ModelId | None
    cli_version: VersionText
    output_json: OutputJson | None
    """The JSON text the CLI gave (extracted, not yet validated: core checks it, task B2)."""
    output_sha256: Sha256Hex | None
    started_utc_ns: UtcNs
    received_utc_ns: UtcNs
    latency_ms: Count
    usage: CallUsage
    exit_code: ExitCode | None
    signal: SignalNumber | None
    stderr_sha256: Sha256Hex | None
    quota_until_utc_ns: UtcNs | None
    lockdown_ok: StrictBool
    native_completion: NativeCallCompletionV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.outcome is CallOutcome.OK:
            if self.reason is not None or self.output_json is None:
                raise ValueError("an OK result carries an answer and no reason")
            digest = hashlib.sha256(self.output_json.encode("utf-8")).hexdigest()
            if self.output_sha256 != digest:
                raise ValueError("output_sha256 is not the SHA-256 of output_json")
        elif self.reason is None or self.output_json is not None or self.output_sha256 is not None:
            raise ValueError("an ABSTAIN result carries a reason and no answer")
        if self.lockdown_ok == (self.reason is BrainReason.LOCKDOWN_VIOLATION):
            raise ValueError("lockdown_ok is false exactly when the reason is LOCKDOWN_VIOLATION")
        if self.quota_until_utc_ns is not None and self.reason is not BrainReason.QUOTA_EXHAUSTED:
            raise ValueError("quota_until_utc_ns belongs to a QUOTA_EXHAUSTED result only")
        # A physical ordinary companion preserves actual caller UTC labels;
        # Core still owns the original MONO/peer/INV/effect verdict separately.
        if self.received_utc_ns < self.started_utc_ns and (
            self.native_completion is None or type(self) is not BrainCallResult
        ):
            raise ValueError("received before started")
        if self.exit_code is not None and self.signal is not None:
            raise ValueError("a process ends with an exit code or by a signal, not both")
        return self


class SignInEvent(WireModel):
    """``signin.event``: one step of a sign-in in the runner's PTY, as the portal may see it.

    The raw PTY output never leaves the runner; only these fields do (brain plan task B6).
    """

    session_id: SignInSessionId
    provider_id: ProviderId
    account_id: AccountId
    state: SignInState
    url: SignInUrl | None
    user_code: DeviceCode | None
    needs_paste: StrictBool
    expires_utc_ns: UtcNs | None
    reason: WireCode | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.state in SIGNIN_FINAL_STATES and (
            self.url is not None or self.user_code is not None or self.needs_paste
        ):
            raise ValueError("a finished sign-in relays no URL and no code")
        if self.state is SignInState.WAITING_USER and (
            self.url is None or not (self.needs_paste or self.user_code is not None)
        ):
            raise ValueError("WAITING_USER needs a URL and either a paste prompt or a device code")
        if self.state is SignInState.FAILED and self.reason is None:
            raise ValueError("a FAILED sign-in names its reason")
        return self


class ProviderStatusReport(WireModel):
    """``status.report``: what the runner found about its CLI and an account (L0 and L1 probes).

    ``None`` is UNKNOWN, and UNKNOWN is never a pass (brain plan section 6).
    """

    provider_id: ProviderId
    account_id: AccountId | None
    installed: StrictBool
    cli_version: VersionText | None
    tree_sha256: Sha256Hex | None
    version_ok: StrictBool | None
    signed_in: StrictBool | None
    auth_method: WireCode | None
    reason: BrainReason | None
    observed_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.installed:
            if self.cli_version is None or self.tree_sha256 is None:
                raise ValueError("an installed CLI has a version and a tree digest")
        elif (
            self.cli_version is not None
            or self.tree_sha256 is not None
            or self.version_ok is True
            or self.signed_in is True
        ):
            raise ValueError("a CLI that is not installed has no version and passes nothing")
        return self


class InstallEvent(WireModel):
    """``install.event``: the runner saw this pinned CLI version active (task B10 installs it)."""

    provider_id: ProviderId
    cli_version: VersionText
    tree_sha256: Sha256Hex
    observed_utc_ns: UtcNs


# --- core to runner ------------------------------------------------------------------------------


class BrainCallRequest(WireModel):
    """``call.request`` (DECISION) and ``probe.canary`` (PROBE): one call to one CLI.

    Core never sends a command line: the runner builds it from its own provider spec (B5, B6).
    A DECISION call works on one evidence pack, named by its full digest and its short reference
    (``pack_ref_of``); a PROBE call has no pack.
    """

    request_id: RequestId
    cycle_id: CycleId
    role: Role
    purpose: CallPurpose
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex | None
    pack_ref: PackRef | None
    system_text: SystemText
    user_text: UserText
    model_id: ModelId
    account_id: AccountId
    deadline_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.output_schema_id == "review.v2":
            raise ValueError("review.v2 requires the explicit MANAGEMENT request variant")
        if self.purpose is CallPurpose.DECISION:
            if self.pack_sha256 is None or self.pack_ref is None:
                raise ValueError("a DECISION call names its evidence pack")
            if self.pack_ref != pack_ref_of(self.pack_sha256):
                raise ValueError("pack_ref is not the short reference of pack_sha256")
            if not self.system_text:
                raise ValueError("a DECISION call has a system text")
        elif self.pack_sha256 is not None or self.pack_ref is not None:
            raise ValueError("a PROBE call carries no pack")
        return self


class ManagementCallRequest(WireModel):
    """Explicit management variant; the legacy cycle slot carries a genuine mrv_.

    This is neither an entry cycle nor a candidate. The scope owns the original
    request/evidence/versions/deadline; actual producer authority is checked by Core.
    """

    request_id: RequestId
    cycle_id: ManagementReviewId
    role: Literal[Role.FINAL]
    purpose: Literal[CallPurpose.DECISION]
    output_schema_id: Literal["review.v2"]
    pack_sha256: Sha256Hex
    pack_ref: ManagementPackRef
    system_text: SystemText
    user_text: UserText
    model_id: ModelId
    account_id: AccountId
    deadline_utc_ns: UtcNs
    scope_kind: Literal["MANAGEMENT"]
    scope: ManagementScopeV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (
            self.cycle_id != self.scope.review_id
            or self.pack_sha256 != self.scope.pack_sha256
            or self.pack_ref != self.scope.pack_ref
            or self.deadline_utc_ns != self.scope.deadline_utc_ns
            or not self.system_text
        ):
            raise ValueError("management request and original scope differ")
        return self


class WorkCallRequestV2(WireModel):
    """One declared WORK member; no legacy request or fictitious market scope."""

    scope_kind: Literal["WORK"]
    declaration_record_hash: Sha256Hex
    binding: DispatchBindingV2
    request_id: DispatchId
    cycle_id: CycleId
    role: Role
    purpose: Literal[CallPurpose.DECISION]
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    system_text: SystemText
    user_text: UserText
    model_id: ModelId
    account_id: AccountId
    deadline_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        definition = self.binding.definition
        work = definition.work.definition
        scope = work.scope
        if (
            self.request_id != self.binding.request_id
            or (
                self.cycle_id,
                self.role,
                self.purpose,
                self.output_schema_id,
                self.pack_sha256,
                self.pack_ref,
                self.model_id,
                self.account_id,
                self.deadline_utc_ns,
            )
            != (
                scope.cycle_id,
                work.role,
                scope.purpose,
                definition.output_schema_id,
                scope.pack_sha256,
                scope.pack_ref,
                definition.model_id,
                scope.account_id,
                scope.deadline_utc_ns,
            )
            or not self.system_text
            or self.pack_ref != pack_ref_of(self.pack_sha256)
            or definition.prompt_sha256 != canonical_sha256((self.system_text, self.user_text))
            or self.output_schema_id == "review.v2"
        ):
            raise ValueError("WORK_REQUEST_BINDING_REFUSED")
        return self


type NativeBrainRequest = BrainCallRequest | ManagementCallRequest | WorkCallRequestV2


def native_request(value: object) -> NativeBrainRequest:
    """Revalidate the exact native variant, including nested MANAGEMENT data."""
    if type(value) not in (BrainCallRequest, ManagementCallRequest, WorkCallRequestV2):
        raise ValueError("native request required")
    held = cast("NativeBrainRequest", value)
    return type(held).model_validate_json(held.model_dump_json(warnings="error"))


InvocationCallId = Annotated[StrictStr, Field(pattern=r"^cal_[0-9A-HJKMNP-TV-Z]{26}$")]
CHARTER_INVOCATION_VERSION: Final = 2


def request_sha256(request: NativeBrainRequest) -> str:
    """Digest the exact native request, revalidating unsafe/mutated frozen models."""
    native = native_request(request)
    return canonical_sha256(native.model_dump(mode="python", warnings="error"))


class InvocationMetadataV1(WireModel):
    """Durable dispatch identity, with no prompt or credential bytes.

    These are data checks. Only the existing authenticated Core connection may
    deliver this context; neither this model nor its probe flag proves a peer.
    """

    v: Literal[1]
    provider_id: ProviderId
    runner_uid: Annotated[StrictInt, Field(ge=0, le=2**32 - 1)]
    start_nonce: StartNonce
    call_id: InvocationCallId
    episode_id: EpisodeId | None
    kind: InvocationKind
    probe_only: StrictBool
    request_sha256: Sha256Hex
    dispatch_record_hash: Sha256Hex
    scope_record_hash: Sha256Hex | None
    issued_utc_ns: UtcNs
    deadline_utc_ns: UtcNs
    output_schema_id: SchemaId
    schema_sha256: Sha256Hex | None

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native invocation version1 required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _metadata_consistent(self)
        return self


class InvocationMetadataV2(WireModel):
    """Decision context bound to the charter of the original durable debit."""

    v: Literal[2]
    provider_id: ProviderId
    runner_uid: Annotated[StrictInt, Field(ge=0, le=2**32 - 1)]
    start_nonce: StartNonce
    call_id: InvocationCallId
    episode_id: EpisodeId | None
    kind: InvocationKind
    probe_only: StrictBool
    request_sha256: Sha256Hex
    dispatch_record_hash: Sha256Hex
    scope_record_hash: Sha256Hex | None
    issued_utc_ns: UtcNs
    deadline_utc_ns: UtcNs
    output_schema_id: SchemaId
    schema_sha256: Sha256Hex | None
    expected_charter_sha256: Sha256Hex
    original_call_window: OriginalCallWindowV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    work_declared_record_hash: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    coordinator_declared_record_hash: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    arming_operation_record_hash: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != CHARTER_INVOCATION_VERSION:
            raise ValueError("native invocation version2 required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _metadata_consistent(self)
        if self.arming_operation_record_hash is not None and (
            self.arming_operation_record_hash != self.scope_record_hash
            or self.kind not in (InvocationKind.RISK, InvocationKind.ARMING)
            or self.original_call_window is None
            or self.work_declared_record_hash is not None
            or self.coordinator_declared_record_hash is not None
            or self.probe_only
        ):
            raise ValueError("closed ARMING invocation context differs")
        if self.kind in PROBE_INVOCATION_KINDS:
            raise ValueError("charter-bound invocation is a decision only")
        if self.work_declared_record_hash is not None and (
            self.work_declared_record_hash != self.scope_record_hash
            or self.probe_only
            or self.coordinator_declared_record_hash is not None
        ):
            raise ValueError("WORK metadata declaration differs")
        if self.coordinator_declared_record_hash is not None and self.probe_only:
            raise ValueError("a coordinator is an original decision call")
        if self.original_call_window is not None and (
            self.work_declared_record_hash is not None
            or self.coordinator_declared_record_hash is not None
            or self.probe_only
        ):
            raise ValueError("ordinary window requires its original ordinary context")
        return self


type NativeInvocationMetadata = InvocationMetadataV1 | InvocationMetadataV2


def _metadata_consistent(context: NativeInvocationMetadata) -> None:
    version: object = context.v
    if type(version) is not int or context.runner_uid != UID_OF[context.provider_id] + 30:
        raise ValueError("invocation runner binding differs")
    if context.call_id != invocation_id_of(
        context.dispatch_record_hash, context.request_sha256, context.kind
    ):
        raise ValueError("invocation call identity differs")
    probe = context.kind in PROBE_INVOCATION_KINDS
    if context.probe_only != probe or (probe and context.episode_id is not None):
        raise ValueError("probe scope differs")
    arming = (
        isinstance(context, InvocationMetadataV2)
        and context.arming_operation_record_hash is not None
    )
    if context.kind is InvocationKind.ARMING and not arming:
        raise ValueError("ARMING needs its closed native operation context")
    discussion = (
        context.kind not in PROBE_INVOCATION_KINDS | {InvocationKind.FORECASTER} and not arming
    )
    if discussion != (context.episode_id is not None):
        raise ValueError("discussion episode required exactly for a discussion")
    if not probe and context.scope_record_hash is None:
        raise ValueError("durable decision scope required")
    if probe and context.scope_record_hash is not None:
        raise ValueError("a probe has no decision scope")
    if not invocation_schema_allowed(context.kind, context.output_schema_id):
        raise ValueError("invocation schema id differs")
    without_schema = context.kind in {InvocationKind.STATUS, InvocationKind.VERSION}
    if without_schema != (context.schema_sha256 is None):
        raise ValueError("invocation schema presence differs")
    if context.deadline_utc_ns < context.issued_utc_ns and not (
        isinstance(context, InvocationMetadataV2)
        and (
            context.work_declared_record_hash is not None
            or context.original_call_window is not None
        )
    ):
        raise ValueError("invocation deadline elapsed")


class BrainInvocationV1(WireModel):
    """One composite, versioned request/context frame; no pairing by arrival order.

    Old readers refuse the new verb. Legacy request/result bodies keep exactly
    their original fields. Schema bytes and every request field are digest-bound.
    """

    context: InvocationMetadataV1
    request: ManagementCallRequest | BrainCallRequest = Field(repr=False)
    output_schema_json: (
        Annotated[StrictStr, AfterValidator(_utf8_capped(32 * 1024, non_empty=True))] | None
    ) = Field(repr=False)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _invocation_consistent(self.context, self.request, self.output_schema_json)
        return self


class BrainInvocationV2(WireModel):
    """Closed charter-bound decision frame; legacy V1 and outer wire1 stay intact."""

    context: InvocationMetadataV2
    request: ManagementCallRequest | BrainCallRequest = Field(repr=False)
    output_schema_json: (
        Annotated[StrictStr, AfterValidator(_utf8_capped(32 * 1024, non_empty=True))] | None
    ) = Field(repr=False)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _invocation_consistent(self.context, self.request, self.output_schema_json)
        if self.context.work_declared_record_hash is not None:
            raise ValueError("WORK context requires the closed WORK frame")
        if (
            self.context.coordinator_declared_record_hash is not None
            and type(self.request) is not BrainCallRequest
        ):
            raise ValueError("a coordinator needs its original ordinary request")
        return self


class WorkInvocationV2(WireModel):
    """Original WORK request and the existing authenticated charter-bound metadata."""

    context: InvocationMetadataV2
    request: WorkCallRequestV2 = Field(repr=False)
    call_window: OriginalCallWindowV1
    output_schema_json: (
        Annotated[StrictStr, AfterValidator(_utf8_capped(32 * 1024, non_empty=True))] | None
    ) = Field(repr=False)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _invocation_consistent(self.context, self.request, self.output_schema_json)
        if (
            self.context.scope_record_hash != self.request.declaration_record_hash
            or self.context.work_declared_record_hash != self.request.declaration_record_hash
            or self.context.episode_id
            != self.request.binding.definition.work.definition.scope.episode_id
            or self.call_window.expires_mono_ns - self.call_window.issued_mono_ns
            > CALL_EXPORT_MAX_LIFETIME_NS
        ):
            raise ValueError("WORK_INVOCATION_SCOPE_REFUSED")
        return self


class WorkCallResultV2(BrainCallResult):
    """Only a WORK result may carry req2_; old result fields/validators stay intact."""

    request_id: DispatchId
    scope_kind: Literal["WORK"]
    context: InvocationMetadataV2

    @model_validator(mode="after")
    def _work_consistent(self) -> Self:
        if (
            self.context.provider_id is not self.provider_id
            or self.context.probe_only
            or self.context.work_declared_record_hash is None
        ):
            raise ValueError("WORK_RESULT_CONTEXT_REFUSED")
        return self


class WorkCallCancelV2(WireModel):
    request_id: DispatchId
    declaration_record_hash: Sha256Hex
    call_id: InvocationCallId


type NativeBrainInvocation = BrainInvocationV1 | BrainInvocationV2 | WorkInvocationV2


def raw_call_bytes(frame: NativeBrainInvocation) -> bytes:
    """Exact existing native call payload; independent of the later invocation hash."""
    native = native_invocation(frame)
    body = {"system_text": native.request.system_text, "user_text": native.request.user_text}
    if native.output_schema_json is not None:
        body["schema_id"] = native.request.output_schema_id
        body["schema_json"] = native.output_schema_json
    value: dict[str, object] = {
        "call_id": native.context.call_id,
        "episode_id": native.context.episode_id,
        "kind": native.context.kind.value,
        "role": native.request.role.value,
        "model": native.request.model_id,
        "body": body,
    }
    if isinstance(native, BrainInvocationV2 | WorkInvocationV2):
        value["version"] = "2"
        value["expected_charter_sha256"] = native.context.expected_charter_sha256
    return canonical_bytes(value)


def native_invocation(value: object) -> NativeBrainInvocation:
    """Revalidate the exact closed composite variant without changing its version."""
    if type(value) not in (BrainInvocationV1, BrainInvocationV2, WorkInvocationV2):
        raise ValueError("native composite invocation required")
    held = cast("NativeBrainInvocation", value)
    return type(held).model_validate_json(held.model_dump_json(warnings="error"))


def _invocation_consistent(
    context: NativeInvocationMetadata, request: NativeBrainRequest, schema_json: str | None
) -> None:
    if request_sha256(request) != context.request_sha256:
        raise ValueError("invocation request digest differs")
    if (
        request.deadline_utc_ns != context.deadline_utc_ns
        or request.output_schema_id != context.output_schema_id
        or request.role not in INVOCATION_ROLES[context.kind]
        or (request.purpose is CallPurpose.PROBE) != context.probe_only
    ):
        raise ValueError("invocation request context differs")
    if type(request) is ManagementCallRequest and (
        context.kind is not InvocationKind.FINAL or context.episode_id != request.scope.episode_id
    ):
        raise ValueError("management invocation scope differs")
    if (
        isinstance(context, InvocationMetadataV2)
        and context.original_call_window is not None
        and (type(request) is not BrainCallRequest or request.purpose is not CallPurpose.DECISION)
    ):
        raise ValueError("ordinary window needs its original ordinary DECISION request")
    if (schema_json is None) != (context.schema_sha256 is None):
        raise ValueError("invocation schema presence differs")
    if schema_json is not None:
        data = schema_json.encode("ascii")
        parsed = loads_strict(data)
        if type(parsed) is not dict or canonical_bytes(parsed) != data:
            raise ValueError("invocation schema must be a canonical object")
        if hashlib.sha256(data).hexdigest() != context.schema_sha256:
            raise ValueError("invocation schema digest differs")


class InvocationReplayGuard:
    """Deny-only pairing/replay checks AFTER native Core-link authentication.

    A fresh guard belongs to one HELLO nonce. It grants no authentication and
    cannot be used to bypass BrainLinkClient's kernel/connection/ACK checks.
    """

    def __init__(self, hello: RunnerHello, runner_uid: int) -> None:
        if type(hello) is not RunnerHello or type(runner_uid) is not int:
            raise ValueError("native runner context required")
        self._hello = RunnerHello.model_validate(
            {name: getattr(hello, name) for name in RunnerHello.model_fields}, strict=True
        )
        if runner_uid != UID_OF[hello.provider_id] + 30:
            raise ValueError("runner uid differs")
        self._uid = runner_uid
        self._seen_calls: set[str] = set()
        self._seen_requests: set[str] = set()
        self._last: int | None = None

    def take(
        self,
        invocation: NativeBrainInvocation,
        now_utc_ns: int,
        *,
        now_mono_ns: int | None = None,
        boot_id: str | None = None,
        time_namespace: str | None = None,
    ) -> NativeBrainInvocation:
        if type(now_utc_ns) is not int:
            raise ValueError("native invocation and clock required")
        native = native_invocation(invocation)
        context = native.context
        ordinary_window = (
            context.original_call_window if isinstance(context, InvocationMetadataV2) else None
        )
        window = native.call_window if isinstance(native, WorkInvocationV2) else ordinary_window
        if window is not None and (
            type(now_mono_ns) is not int
            or (boot_id, time_namespace) != (window.boot_id, window.time_namespace)
            or not window.issued_mono_ns <= now_mono_ns < window.expires_mono_ns
        ):
            raise ValueError(
                "WORK original native window refused"
                if isinstance(native, WorkInvocationV2)
                else "ordinary original native window refused"
            )
        if (
            (context.provider_id, context.runner_uid, context.start_nonce)
            != (self._hello.provider_id, self._uid, self._hello.start_nonce)
            or (
                window is None
                and not context.issued_utc_ns <= now_utc_ns <= context.deadline_utc_ns
            )
            or (window is None and self._last is not None and now_utc_ns < self._last)
            or context.call_id in self._seen_calls
            or native.request.request_id in self._seen_requests
        ):
            raise ValueError("invocation binding, time or replay refused")
        self._seen_calls.add(context.call_id)
        self._seen_requests.add(native.request.request_id)
        if window is None:
            self._last = now_utc_ns
        return native


class CallCancel(WireModel):
    """``call.cancel``: stop that call; its result, if any, ends CANCELLED."""

    request_id: RequestId


class SignInStart(WireModel):
    """``signin.start``: start the official sign-in of one account (core mints the session)."""

    session_id: SignInSessionId
    account_id: AccountId


class SignInCode(WireModel):
    """``signin.code``: the code the user pasted in the portal, for the runner's PTY only.

    The code is kept out of ``repr`` and out of validation errors; it is never logged.
    """

    session_id: SignInSessionId
    code: PasteCode


class SignInCancel(WireModel):
    """``signin.cancel``: end that sign-in session."""

    session_id: SignInSessionId


class SignOut(WireModel):
    """``signout``: run the CLI's official sign-out for one account."""

    account_id: AccountId


class AccountCheck(WireModel):
    """``account.check``: run the status probe for one account; the answer is a status.report."""

    account_id: AccountId


def _status_operation_version(value: object) -> int:
    if type(value) is not int or value != 1:
        raise ValueError("only native integer STATUS operation version1 is spoken")
    return value


StatusOperationVersion = Annotated[StrictInt, BeforeValidator(_status_operation_version)]


class AccountStatusCheckV1(WireModel):
    """Closed post-sign-in STATUS DATA under the existing ``account.check`` verb.

    Identity comes from a separately owned Core intent, not from decoding this
    message. No model, path, provider or execution permission is supplied here.
    """

    operation_version: StatusOperationVersion
    account_id: AccountId
    session_id: SignInSessionId
    operation_id: Sha256Hex
    context_sha256: Sha256Hex


class AccountStatusReportV1(WireModel):
    """Correlated STATUS DATA; deliberately separate from the legacy report type.

    No Core receipt, native cleanup, signed-in admission or DONE_OK follows merely
    from constructing or decoding this value. Those consumers are not this codec.
    """

    operation_version: StatusOperationVersion
    session_id: SignInSessionId
    operation_id: Sha256Hex
    context_sha256: Sha256Hex
    provider_id: ProviderId
    account_id: AccountId
    installed: StrictBool
    cli_version: VersionText | None
    tree_sha256: Sha256Hex | None
    version_ok: StrictBool | None
    signed_in: StrictBool | None
    auth_method: WireCode | None
    reason: BrainReason | None
    observed_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # Reuse the existing DATA consistency rule without inheriting its type:
        # legacy isinstance handlers must never consume this operation report.
        ProviderStatusReport.model_validate(
            {name: getattr(self, name) for name in ProviderStatusReport.model_fields}, strict=True
        )
        return self


CURRENT_STATUS_OPERATION_VERSION: Final = 2


def _current_status_operation_version(value: object) -> int:
    if type(value) is not int or value != CURRENT_STATUS_OPERATION_VERSION:
        raise ValueError("only native integer current STATUS operation version2 is spoken")
    return value


CurrentStatusOperationVersion = Annotated[
    StrictInt, BeforeValidator(_current_status_operation_version)
]


class AccountStatusCheckV2(WireModel):
    """Current-account STATUS DATA only; no sign-in, permit or execution authority."""

    operation_version: CurrentStatusOperationVersion
    account_id: AccountId
    operation_id: Sha256Hex
    context_sha256: Sha256Hex


class AccountStatusReportV2(WireModel):
    """Closed current-account result DATA, never a native completed receipt."""

    operation_version: CurrentStatusOperationVersion
    operation_id: Sha256Hex
    context_sha256: Sha256Hex
    provider_id: ProviderId
    account_id: AccountId
    installed: StrictBool
    cli_version: VersionText | None
    tree_sha256: Sha256Hex | None
    version_ok: StrictBool | None
    signed_in: StrictBool | None
    auth_method: WireCode | None
    reason: BrainReason | None
    observed_utc_ns: UtcNs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        ProviderStatusReport.model_validate(
            {name: getattr(self, name) for name in ProviderStatusReport.model_fields}, strict=True
        )
        return self


# Distinct HUMAN account-operation DATA. Native producers own all authority.
AccountOperationPurpose = Literal["LOGOUT", "REMOVE"]
AccountOperationReason = Literal[
    "OPERATION_NOT_CURRENT",
    "ACCOUNT_BUSY",
    "ACCOUNT_REFUSED",
    "CONTEXT_REFUSED",
    "REQUEST_REPLAYED",
    "PROFILE_HELD",
    "BUDGET_UNAVAILABLE",
    "SIGNED_OUT_VERIFIER_UNAVAILABLE",
    "OFFICIAL_LOGOUT_UNCAPTURED",
    "NATIVE_IDENTITY_REFUSED",
    "DEADLINE",
    "CANCELLED",
    "CLEANUP_UNCONFIRMED",
    "EFFECT_UNKNOWN",
    "ROOT_IO_REFUSED",
    "JOURNAL_IO_REFUSED",
]
_OperationRequestId = Annotated[
    str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_OperationNonce = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")]
_OperationMono = Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]


class _AccountOperationIdentity(WireModel):
    provider_id: ProviderId
    account_id: AccountId
    request_id: _OperationRequestId
    purpose: AccountOperationPurpose
    operation_id: Sha256Hex
    admin_record_hash: Sha256Hex
    intent_record_hash: Sha256Hex
    publication_record_hash: Sha256Hex
    context_sha256: Sha256Hex
    start_nonce: _OperationNonce


class AccountOperationRequestV1(_AccountOperationIdentity):
    account_operation_version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    action: Literal["RUN"]
    boot_id: Annotated[
        str, Field(strict=True, pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    ]
    time_namespace: Annotated[
        str, Field(strict=True, pattern=r"^(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)$")
    ]
    issued_mono_ns: _OperationMono
    expires_mono_ns: _OperationMono

    @model_validator(mode="after")
    def _deadline(self) -> Self:
        if not self.issued_mono_ns < self.expires_mono_ns:
            raise ValueError("original deadline required")
        return self


class AccountOperationCancelV1(_AccountOperationIdentity):
    account_operation_version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    action: Literal["CANCEL"]
    boot_id: Annotated[
        str, Field(strict=True, pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    ]
    time_namespace: Annotated[
        str, Field(strict=True, pattern=r"^(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)$")
    ]
    issued_mono_ns: _OperationMono
    expires_mono_ns: _OperationMono

    @model_validator(mode="after")
    def _deadline(self) -> Self:
        if not self.issued_mono_ns < self.expires_mono_ns:
            raise ValueError("original deadline required")
        return self

    reason: Literal["CANCELLED", "DEADLINE", "SESSION_ENDED", "ACCOUNT_REVOKED"]


class AccountOperationContextV1(WireModel):
    """Protected-file DATA grammar; only native journal publishers provide custody."""

    format: Literal["brain.account-operation.context.v1"]
    provider_id: ProviderId
    account_id: AccountId
    request_id: _OperationRequestId
    purpose: AccountOperationPurpose
    operation_id: Sha256Hex
    admin_record_hash: Sha256Hex
    intent_record_hash: Sha256Hex
    start_nonce: _OperationNonce
    account_add_record_hash: Sha256Hex
    human_device_id: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
    boot_id: Annotated[
        str, Field(strict=True, pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    ]
    time_namespace: Annotated[
        str, Field(strict=True, pattern=r"^(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)$")
    ]
    issued_mono_ns: _OperationMono
    expires_mono_ns: _OperationMono
    cli_version: VersionText
    tree_sha256: Sha256Hex
    installation_sha256: Sha256Hex
    budget_policy_sha256: Sha256Hex

    @model_validator(mode="after")
    def _deadline(self) -> Self:
        if not self.issued_mono_ns < self.expires_mono_ns:
            raise ValueError("original deadline required")
        return self


class AccountOperationHelperTerminalV1(WireModel):
    type: Literal["helper.exit"]
    version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    reason: Literal[
        "EXITED", "RSS_LIMIT", "TIMEOUT", "CANCELLED", "DISCONNECTED", "INVALID_CONTROL"
    ]
    wait_status: Annotated[int, Field(strict=True, ge=0, le=65535)]
    peak_rss_bytes: Annotated[int, Field(strict=True, ge=0, le=MAX_INT64)]
    cleanup: Literal["COMPLETE"]


class AccountOperationPhaseReceiptV1(WireModel):
    phase: Literal["LOGOUT", "POST_LOGOUT_STATUS"]
    terminal: AccountOperationHelperTerminalV1
    stdout_bytes: Annotated[int, Field(strict=True, ge=0, le=4 * 1024 * 1024)]
    stderr_bytes: Annotated[int, Field(strict=True, ge=0, le=256 * 1024)]
    stdout_sha256: Sha256Hex
    stderr_sha256: Sha256Hex
    detector_id: (
        Literal["CLAUDE_AUTH_STATUS_JSON_V1", "CODEX_LOGIN_STATUS_TEXT_V1", "GROK_MODELS_TEXT_V1"]
        | None
    )
    detector_sha256: Sha256Hex | None
    verdict: Literal["LOGOUT_COMMAND_COMPLETE", "VERIFIED_SIGNED_OUT", "UNKNOWN"]

    @model_validator(mode="after")
    def _phase(self) -> Self:
        if self.phase == "LOGOUT" and (
            self.detector_id is not None or self.detector_sha256 is not None
        ):
            raise ValueError("logout detector forbidden")
        if (
            self.phase == "POST_LOGOUT_STATUS"
            and self.verdict == "VERIFIED_SIGNED_OUT"
            and (self.detector_id is None or self.detector_sha256 is None)
        ):
            raise ValueError("signed-out detector required")
        if self.verdict != "UNKNOWN":
            expected = (
                "LOGOUT_COMMAND_COMPLETE" if self.phase == "LOGOUT" else "VERIFIED_SIGNED_OUT"
            )
            if (
                self.verdict != expected
                or self.terminal.reason != "EXITED"
                or self.terminal.wait_status & 0xFF
            ):
                raise ValueError("positive phase requires normal native terminal")
        return self


class AccountOperationResultV1(_AccountOperationIdentity):
    format: Literal["brain.account-operation.result.v1"]
    core_dispatch_claim_sha256: Sha256Hex
    root_claim_id: _OperationNonce | None
    root_claim_sha256: Sha256Hex | None
    disposition: Literal["COMPLETED", "REFUSED", "CANCELLED", "UNKNOWN"]
    effect: Literal["NONE_PROVEN", "SIGNED_OUT", "REMOVED", "UNKNOWN"]
    cleanup: Literal["NOT_STARTED", "COMPLETE", "UNCONFIRMED"]
    reason: AccountOperationReason | None
    phases: Annotated[tuple[AccountOperationPhaseReceiptV1, ...], Field(max_length=2)]
    home_custody_sha256: Sha256Hex | None
    home_outcome: Literal["UNCHANGED", "REMOVED_VERIFIED", "UNKNOWN"]
    root_terminal_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _outcome(self) -> Self:
        names = tuple(row.phase for row in self.phases)
        if names not in {(), ("LOGOUT",), ("LOGOUT", "POST_LOGOUT_STATUS")}:
            raise ValueError("phase order")
        if (self.root_claim_id is None) != (self.root_claim_sha256 is None):
            raise ValueError("claim pair")
        claimed_not_started = (
            self.disposition == "UNKNOWN"
            and self.effect == "UNKNOWN"
            and self.cleanup == "NOT_STARTED"
            and not self.phases
            and self.root_claim_id is not None
            and self.root_claim_sha256 is not None
            and self.home_custody_sha256 is not None
            and self.root_terminal_sha256 is not None
            and self.reason in {"EFFECT_UNKNOWN", "ROOT_IO_REFUSED"}
            and self.home_outcome == ("UNCHANGED" if self.purpose == "LOGOUT" else "UNKNOWN")
        )
        if (
            self.cleanup == "NOT_STARTED"
            and not claimed_not_started
            and (self.effect != "NONE_PROVEN" or self.phases or self.root_claim_id is not None)
        ):
            raise ValueError("not-started consistency")
        if self.disposition == "COMPLETED":
            expected = "SIGNED_OUT" if self.purpose == "LOGOUT" else "REMOVED"
            if (
                self.effect != expected
                or self.cleanup != "COMPLETE"
                or self.reason is not None
                or names != ("LOGOUT", "POST_LOGOUT_STATUS")
                or self.phases[0].verdict != "LOGOUT_COMMAND_COMPLETE"
                or self.phases[1].verdict != "VERIFIED_SIGNED_OUT"
                or self.root_claim_id is None
                or self.root_terminal_sha256 is None
                or self.home_custody_sha256 is None
                or self.home_outcome
                != ("UNCHANGED" if self.purpose == "LOGOUT" else "REMOVED_VERIFIED")
            ):
                raise ValueError("completion evidence required")
        elif self.reason is None:
            raise ValueError("noncompletion reason required")
        return self


class AccountOperationReportV1(WireModel):
    account_operation_version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    action: Literal["RESULT"]
    result: AccountOperationResultV1


class AccountOperationLookupControlV1(WireModel):
    """Read-only metadata request, not an effect dispatch or renewed operation permit."""

    account_operation_version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    action: Literal["LOOKUP"]
    operation_id: Sha256Hex
    provider_id: ProviderId
    account_id: AccountId
    session_start_nonce: _OperationNonce
    lookup_nonce: _OperationNonce


class AccountOperationLookupReportV1(WireModel):
    account_operation_version: Annotated[Literal[1], BeforeValidator(_status_operation_version)]
    action: Literal["LOOKUP_RESULT"]
    operation_id: Sha256Hex
    provider_id: ProviderId
    account_id: AccountId
    session_start_nonce: _OperationNonce
    lookup_nonce: _OperationNonce
    record_hash: Sha256Hex
    stage: Literal["UNKNOWN"]
    result_sha256: Sha256Hex


class AccountOperationHistoryV1(WireModel):
    format: Literal["brain.account-operation.history.reply.v1"]
    nonce: _OperationNonce
    operation_id: Sha256Hex
    request: AccountOperationRequestV1
    request_sha256: Sha256Hex
    core_dispatch_claim_sha256: Sha256Hex
    record_hash: Sha256Hex
    stage: Literal["UNKNOWN", "TERMINAL"]
    result: AccountOperationResultV1 | None
    result_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _history_binding(self) -> Self:
        if (
            self.operation_id != self.request.operation_id
            or self.request_sha256 != canonical_sha256(self.request.model_dump(mode="json"))
        ):
            raise ValueError("history request correlation required")
        if (self.result is None) != (self.result_sha256 is None):
            raise ValueError("history result correlation required")
        if self.stage == "TERMINAL" and self.result is None:
            raise ValueError("terminal result required")
        if self.result is not None and (
            self.result.operation_id != self.operation_id
            or self.result.core_dispatch_claim_sha256 != self.core_dispatch_claim_sha256
            or canonical_sha256(self.result.model_dump(mode="json")) != self.result_sha256
        ):
            raise ValueError("history result digest required")
        if self.result is not None:
            for key in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "admin_record_hash",
                "intent_record_hash",
                "publication_record_hash",
                "context_sha256",
                "start_nonce",
            ):
                if getattr(self.result, key) != getattr(self.request, key):
                    raise ValueError("history original identity required")
        return self


class AccountOperationLookupCompleteV1(WireModel):
    format: Literal["brain.account-operation.lookup-complete.request.v1"]
    nonce: _OperationNonce
    request: AccountOperationRequestV1
    core_dispatch_claim_sha256: Sha256Hex
    expected_record_hash: Sha256Hex
    root_claim_sha256: Sha256Hex | None
    root_terminal_sha256: Sha256Hex
    result: AccountOperationResultV1

    @model_validator(mode="after")
    def _lookup_result_binding(self) -> Self:
        if (
            self.result.operation_id != self.request.operation_id
            or self.result.core_dispatch_claim_sha256 != self.core_dispatch_claim_sha256
            or self.result.root_claim_sha256 != self.root_claim_sha256
            or self.result.root_terminal_sha256 != self.root_terminal_sha256
        ):
            raise ValueError("lookup terminal correlation required")
        for key in (
            "provider_id",
            "account_id",
            "purpose",
            "request_id",
            "admin_record_hash",
            "intent_record_hash",
            "publication_record_hash",
            "context_sha256",
            "start_nonce",
        ):
            if getattr(self.result, key) != getattr(self.request, key):
                raise ValueError("lookup original request required")
        terminal = self.result.model_dump(mode="json")
        terminal.pop("root_terminal_sha256")
        terminal["format"] = "helper.account-operation.exit.v1"
        if canonical_sha256(terminal) != self.root_terminal_sha256:
            raise ValueError("lookup original terminal digest required")
        return self


class AccountOperationLookupAckV1(WireModel):
    format: Literal["brain.account-operation.lookup-complete.reply.v1"]
    nonce: _OperationNonce
    operation_id: Sha256Hex
    request_sha256: Sha256Hex
    core_dispatch_claim_sha256: Sha256Hex
    root_claim_sha256: Sha256Hex | None
    root_terminal_sha256: Sha256Hex
    result_sha256: Sha256Hex
    previous_record_hash: Sha256Hex
    record_hash: Sha256Hex
    stage: Literal["UNKNOWN"]
    state: Literal["COMMITTED", "RETAINED_IDENTICAL"]


class AccountOperationCurrentV1(WireModel):
    format: Literal["brain.account-operation.current.reply.v1"]
    nonce: _OperationNonce
    request: AccountOperationRequestV1
    account_add_record_hash: Sha256Hex
    boot_id: Annotated[str, Field(strict=True, min_length=36, max_length=36)]
    time_namespace: Annotated[str, Field(strict=True, min_length=1, max_length=64)]
    issued_mono_ns: _OperationMono
    expires_mono_ns: _OperationMono
    runner_uid: Annotated[int, Field(strict=True, ge=0)]
    cli_uid: Annotated[int, Field(strict=True, ge=0)]
    cli_version: VersionText
    tree_sha256: Sha256Hex
    installation_sha256: Sha256Hex
    budget_policy_sha256: Sha256Hex
    release: dict[str, StrictStr | StrictInt]
    stage: Literal["PUBLISHED", "DISPATCH_CLAIMED"]

    @model_validator(mode="after")
    def _current_binding(self) -> Self:
        if any(
            getattr(self, key) != getattr(self.request, key)
            for key in (
                "boot_id",
                "time_namespace",
                "issued_mono_ns",
                "expires_mono_ns",
            )
        ) or set(self.release) != {"sv", "seq", "bundle_sha256", "table_sha256", "receipt_sha256"}:
            raise ValueError("current binding required")
        sv, seq = self.release["sv"], self.release["seq"]
        if (
            type(sv) is not str
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", sv) is None
            or type(seq) is not int
            or not 0 < seq <= MAX_INT64
            or self.cli_uid != UID_OF[self.request.provider_id]
            or self.runner_uid != UID_OF[self.request.provider_id] + 30
        ):
            raise ValueError("native release and provider identity required")
        for name in ("bundle_sha256", "table_sha256", "receipt_sha256"):
            value = self.release[name]
            if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise ValueError("native release digest required")
        return self


class AccountOperationClaimV1(WireModel):
    format: Literal["brain.account-operation.claim.reply.v1"]
    nonce: _OperationNonce
    request: AccountOperationRequestV1
    core_dispatch_claim_sha256: Sha256Hex
    current: AccountOperationCurrentV1
    claim_state: Literal["FRESH", "RETAINED_IDENTICAL", "UNKNOWN"]


class AccountOperationCompletionAckV1(WireModel):
    format: Literal["brain.account-operation.complete.reply.v1"]
    nonce: _OperationNonce
    operation_id: Sha256Hex
    result_sha256: Sha256Hex
    completion_record_hash: Sha256Hex
    state: Literal["COMMITTED", "RETAINED_IDENTICAL", "UNKNOWN"]


class AccountOperationCancelAckV1(WireModel):
    format: Literal["brain.account-operation.cancel.reply.v1"]
    nonce: _OperationNonce
    operation_id: Sha256Hex
    state: Literal["REVOKED", "RETAINED_REVOKED", "UNKNOWN"]
    root_cleanup: Literal["NOT_ASSERTED"]


LINK_BODY_MODELS: Final[Mapping[LinkVerb, type[WireModel]]] = MappingProxyType(
    {
        LinkVerb.HELLO: RunnerHello,
        LinkVerb.CALL_RESULT: BrainCallResult,
        LinkVerb.SIGNIN_EVENT: SignInEvent,
        LinkVerb.STATUS_REPORT: ProviderStatusReport,
        LinkVerb.INSTALL_EVENT: InstallEvent,
        LinkVerb.CALL_REQUEST: BrainCallRequest,
        LinkVerb.CALL_CANCEL: CallCancel,
        LinkVerb.SIGNIN_START: SignInStart,
        LinkVerb.SIGNIN_CODE: SignInCode,
        LinkVerb.SIGNIN_CANCEL: SignInCancel,
        LinkVerb.SIGNOUT: SignOut,
        LinkVerb.ACCOUNT_CHECK: AccountCheck,
        LinkVerb.PROBE_CANARY: BrainCallRequest,
        LinkVerb.CALL_INVOKE: BrainInvocationV1,
        LinkVerb.CALL_INVOKE_V2: BrainInvocationV2,
        LinkVerb.WORK_INVOKE_V2: WorkInvocationV2,
        LinkVerb.WORK_RESULT_V2: WorkCallResultV2,
        LinkVerb.WORK_CANCEL_V2: WorkCallCancelV2,
    }
)
"""The body model of every verb."""
_ACCOUNT_STATUS_BODY_MODELS: Final[Mapping[LinkVerb, type[WireModel]]] = MappingProxyType(
    {
        LinkVerb.ACCOUNT_CHECK: AccountStatusCheckV1,
        LinkVerb.STATUS_REPORT: AccountStatusReportV1,
    }
)

_CURRENT_ACCOUNT_STATUS_BODY_MODELS: Final[Mapping[LinkVerb, type[WireModel]]] = MappingProxyType(
    {
        LinkVerb.ACCOUNT_CHECK: AccountStatusCheckV2,
        LinkVerb.STATUS_REPORT: AccountStatusReportV2,
    }
)

_PURPOSE_OF_VERB: Final[Mapping[LinkVerb, CallPurpose]] = MappingProxyType(
    {LinkVerb.CALL_REQUEST: CallPurpose.DECISION, LinkVerb.PROBE_CANARY: CallPurpose.PROBE}
)


# --- frames -------------------------------------------------------------------------------------


class FrameFault(StrEnum):
    """Why a frame was refused."""

    TRUNCATED = "TRUNCATED"
    EMPTY = "EMPTY"
    TOO_LARGE = "TOO_LARGE"
    LENGTH_MISMATCH = "LENGTH_MISMATCH"
    NOT_JSON = "NOT_JSON"
    NOT_OBJECT = "NOT_OBJECT"
    BAD_ENVELOPE = "BAD_ENVELOPE"
    BAD_VERSION = "BAD_VERSION"
    UNKNOWN_VERB = "UNKNOWN_VERB"
    BODY_NOT_OBJECT = "BODY_NOT_OBJECT"
    BAD_BODY = "BAD_BODY"
    NOT_CANONICAL = "NOT_CANONICAL"


class FrameError(ValueError):
    """A frame was refused; ``fault`` says why. The message never holds a value of the body."""

    def __init__(self, fault: FrameFault, detail: str) -> None:
        super().__init__(f"{fault.value}: {detail}")
        self.fault = fault


@dataclass(frozen=True, slots=True)
class LinkFrame:
    """One message of the link: a verb and the body model of that verb."""

    verb: LinkVerb
    body: WireModel

    def __post_init__(self) -> None:
        verb: object = self.verb
        if not isinstance(verb, LinkVerb) or (
            type(self.body) is not LINK_BODY_MODELS[verb]
            and type(self.body) is not _ACCOUNT_STATUS_BODY_MODELS.get(verb)
            and type(self.body) is not _CURRENT_ACCOUNT_STATUS_BODY_MODELS.get(verb)
            and not (
                verb is LinkVerb.SIGNOUT
                and type(self.body)
                in {
                    AccountOperationRequestV1,
                    AccountOperationCancelV1,
                    AccountOperationLookupControlV1,
                }
            )
            and not (
                verb is LinkVerb.STATUS_REPORT
                and type(self.body) in {AccountOperationReportV1, AccountOperationLookupReportV1}
            )
        ):
            raise FrameError(FrameFault.BAD_BODY, "the body is not the model of the verb")
        purpose = _PURPOSE_OF_VERB.get(verb)
        if purpose is not None and getattr(self.body, "purpose", None) is not purpose:
            raise FrameError(FrameFault.BAD_BODY, f"{verb.value} carries a {purpose.value} call")


def _status_body_bound(data: bytes) -> None:
    if len(data) > MAX_ACCOUNT_STATUS_BYTES:
        raise FrameError(FrameFault.TOO_LARGE, "STATUS operation metadata exceeds its body cap")


def _status_encode_body(verb: LinkVerb, body: WireModel) -> dict[str, object]:
    model = _ACCOUNT_STATUS_BODY_MODELS.get(verb)
    if type(body) is _CURRENT_ACCOUNT_STATUS_BODY_MODELS.get(verb):
        model = _CURRENT_ACCOUNT_STATUS_BODY_MODELS.get(verb)
    if model is None or type(body) is not model:
        raise FrameError(FrameFault.BAD_BODY, "the STATUS body is not the model of the verb")
    try:
        native = model.model_validate(body.model_dump(mode="python"), strict=True)
    except ValidationError as exc:
        raise FrameError(FrameFault.BAD_BODY, _refusal(verb, exc)) from None
    result: dict[str, object] = native.model_dump(mode="python")
    _status_body_bound(canonical_bytes(result))
    return result


def _account_operation_encode(body: WireModel) -> dict[str, object]:
    """Validate the closed account-operation body before canonical encoding."""
    allowed = {
        AccountOperationRequestV1,
        AccountOperationCancelV1,
        AccountOperationReportV1,
        AccountOperationLookupControlV1,
        AccountOperationLookupReportV1,
        AccountOperationResultV1,
        AccountOperationPhaseReceiptV1,
        AccountOperationHelperTerminalV1,
    }
    if type(body) not in allowed:
        raise FrameError(FrameFault.BAD_BODY, "account operation native model required")
    try:
        plain = body.model_dump(mode="python", warnings="error")
        native = type(body).model_validate(plain, strict=True)
        result: dict[str, object] = native.model_dump(mode="python", warnings="error")
    except (ValueError, TypeError) as error:
        raise FrameError(FrameFault.BAD_BODY, "account operation fields refused") from error
    _status_body_bound(canonical_bytes(result))
    return result


def encode_frame(frame: LinkFrame) -> bytes:
    """The bytes of ``frame``: the 4-byte big-endian payload length, then the canonical payload.

    Raises:
        FrameError: TOO_LARGE when the payload is longer than ``MAX_FRAME_BYTES``.
    """
    if type(frame.body) in {
        AccountOperationRequestV1,
        AccountOperationCancelV1,
        AccountOperationReportV1,
        AccountOperationLookupControlV1,
        AccountOperationLookupReportV1,
    }:
        LinkFrame.__post_init__(frame)
        body = _account_operation_encode(frame.body)
    elif isinstance(
        frame.body,
        (AccountStatusCheckV1, AccountStatusReportV1, AccountStatusCheckV2, AccountStatusReportV2),
    ):
        LinkFrame.__post_init__(frame)
        body = _status_encode_body(frame.verb, frame.body)
    else:
        body = frame.body.model_dump(mode="python")
    envelope = {"v": WIRE_VERSION, "verb": frame.verb.value, "body": body}
    payload = canonical_bytes(envelope)
    if len(payload) > MAX_FRAME_BYTES:
        raise FrameError(FrameFault.TOO_LARGE, f"{len(payload)} bytes > {MAX_FRAME_BYTES}")
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def frame_length(header: bytes) -> int:
    """The payload length that a 4-byte frame header announces, judged before the payload is read.

    Raises:
        FrameError: TRUNCATED (not 4 bytes), EMPTY (0) or TOO_LARGE (over ``MAX_FRAME_BYTES``).
    """
    if len(header) != FRAME_HEADER_BYTES:
        raise FrameError(FrameFault.TRUNCATED, f"a header has {FRAME_HEADER_BYTES} bytes")
    size = int.from_bytes(header, "big")
    if size == 0:
        raise FrameError(FrameFault.EMPTY, "an empty payload")
    if size > MAX_FRAME_BYTES:
        raise FrameError(FrameFault.TOO_LARGE, f"{size} bytes > {MAX_FRAME_BYTES}")
    return size


def _parsed_payload(payload: bytes) -> dict[str, object]:
    try:
        tree = loads_strict(payload)
    except CanonicalJsonError as exc:
        raise FrameError(FrameFault.NOT_JSON, str(exc)) from None
    if not isinstance(tree, dict):
        raise FrameError(FrameFault.NOT_OBJECT, "the payload is not a JSON object")
    if set(tree) != _ENVELOPE_KEYS:
        raise FrameError(FrameFault.BAD_ENVELOPE, "the keys are not exactly v, verb and body")
    return tree


def _accepted_verb(text: object, accept: frozenset[LinkVerb]) -> LinkVerb:
    if isinstance(text, str):
        for verb in accept:
            if text == verb.value:
                return verb
    raise FrameError(FrameFault.UNKNOWN_VERB, "not a verb this side accepts")


def _refusal(verb: LinkVerb, error: ValidationError) -> str:
    """Where and why the body was refused: field and error type, never the value."""
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or "body"
    return f"{verb.value} {where}: {first['type']} ({error.error_count()} error(s))"


def _body_model(verb: LinkVerb, body: dict[str, object]) -> WireModel:
    if "account_operation_version" in body:
        operation_models: dict[tuple[LinkVerb, object], type[WireModel]] = {
            (LinkVerb.SIGNOUT, "RUN"): AccountOperationRequestV1,
            (LinkVerb.SIGNOUT, "CANCEL"): AccountOperationCancelV1,
            (LinkVerb.SIGNOUT, "LOOKUP"): AccountOperationLookupControlV1,
            (LinkVerb.STATUS_REPORT, "LOOKUP_RESULT"): AccountOperationLookupReportV1,
            (LinkVerb.STATUS_REPORT, "RESULT"): AccountOperationReportV1,
        }
        action = body.get("action")
        if type(action) is not str:
            raise FrameError(FrameFault.BAD_BODY, "account operation discriminator")
        operation_model = operation_models.get((verb, action))
        if operation_model is None:
            raise FrameError(FrameFault.BAD_BODY, "account operation discriminator")
        _status_body_bound(canonical_bytes(body))
        try:
            return operation_model.model_validate_json(canonical_bytes(body))
        except ValidationError as exc:
            raise FrameError(FrameFault.BAD_BODY, _refusal(verb, exc)) from None
    operation = _ACCOUNT_STATUS_BODY_MODELS.get(verb) if "operation_version" in body else None
    if (
        type(body.get("operation_version")) is int
        and body["operation_version"] == CURRENT_STATUS_OPERATION_VERSION
    ):
        operation = _CURRENT_ACCOUNT_STATUS_BODY_MODELS.get(verb)
    model = LINK_BODY_MODELS[verb] if operation is None else operation
    data = canonical_bytes(body)
    if operation is not None:
        _status_body_bound(data)
    try:
        return model.model_validate_json(data)
    except ValidationError as exc:
        raise FrameError(FrameFault.BAD_BODY, _refusal(verb, exc)) from None


def decode_frame(frame: bytes, *, accept: frozenset[LinkVerb]) -> LinkFrame:
    """The message in ``frame`` (header and payload), if ``accept`` holds its verb.

    Core decodes application input with ``LINK_VERBS_TO_CORE``, a runner with
    ``LINK_VERBS_TO_RUNNER``. The separate B6 startup acknowledgement decodes only HELLO
    from authenticated core and verifies the exact original RunnerHello before any call.

    Raises:
        FrameError: the frame is refused; ``fault`` says why (see the module docstring).
    """
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    payload = frame[FRAME_HEADER_BYTES:]
    if len(payload) != size:
        raise FrameError(FrameFault.LENGTH_MISMATCH, f"{len(payload)} bytes, {size} announced")
    tree = _parsed_payload(payload)
    version = tree["v"]
    if type(version) is not int or version != WIRE_VERSION:
        raise FrameError(FrameFault.BAD_VERSION, f"only version {WIRE_VERSION} is spoken")
    verb = _accepted_verb(tree["verb"], accept)
    body = tree["body"]
    if not isinstance(body, dict):
        raise FrameError(FrameFault.BODY_NOT_OBJECT, f"the body of {verb.value} is not an object")
    decoded = LinkFrame(verb, _body_model(verb, body))
    if encode_frame(decoded) != frame:
        raise FrameError(FrameFault.NOT_CANONICAL, "not the canonical spelling of the message")
    return decoded
