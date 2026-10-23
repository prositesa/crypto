"""The brain's journal records: one strict model per kind, and the hash chain that links them (L0).

"What exactly does core write down about the brains, so that a replay rebuilds every table and a
changed byte is found?" Core owns a hash-chained JSONL journal (brain plan C4, task B7 writes it);
this module is the vocabulary of its lines and nothing else: it opens no file and reads no clock.

One frozen, strict pydantic model per record kind (``RECORD_MODELS``)::

    (
        CYCLE_STARTED,
        CYCLE_SKIPPED,
        CYCLE_ABORTED,
    )
    (
        AI_CALL,
        POOL,
        CANDIDATE,
        DECISION,
        PREDICTION,
    )
    (
        OUTCOME_LABEL,
        SCORE,
        WEIGHT_SNAPSHOT,
        CALIBRATION_SNAPSHOT,
    )
    PROVIDER_STATE, BRAIN_ADMIN, SECURITY_EVENT, DAY_ANCHOR, CHECKPOINT
    CALL_ATTEMPT  (appended by task B7, after the first vocabulary)

Every record carries its ``kind``, the record version ``v`` and ``at_utc_ns`` (the caller's
injected clock). Ids are checked against their deterministic formulas (``brain_ids``): a record
whose ``prediction_id`` is not the id of its own cycle, symbol, provider, model and role is
refused, and so is one whose ``pack_ref`` is not the short form of its ``pack_sha256``. Hashes of
embedded snapshots are checked against their content. No record holds free text of an answer
except ``AI_CALL``, which keeps the answer text exactly as the CLI gave it (the discussion room
shows it); a PREDICTION, POOL, CANDIDATE or DECISION holds structured fields only, so free text
never reaches a decision (property (g) of task B4). An ABSTAIN is recorded as ABSTAIN with NO
probabilities and NO side: never as LONG, SHORT or HOLD (property (d)). A sign-in code is never
recorded, only its length (``BRAIN_ADMIN.code_chars``).

The chain (``chain``): ``record_hash = SHA-256(canonical_json({"prev_hash": p, "record": r}))``
with ``GENESIS_HASH`` (64 zeros) before the first record, as the Phase 4 records do
(``prev_hash`` and ``record_hash``). A journal line is the canonical JSON of ``{"prev_hash",
"record", "record_hash"}``; ``read_entry`` refuses a line that is not exactly what
``JournalEntry.line`` writes for the record it holds, so ANY changed byte of a line is found at
that line (``verify_chain`` names the position), and a changed or missing line breaks the link of
the next one. Daily files are linked by ``DAY_ANCHOR`` (the last hash of the previous day) and
summed up by ``CHECKPOINT`` (task B7).

Call attempts (task B7): ``CALL_ATTEMPT`` records the life of one call that core itself owns, in
two events. ``BEGIN`` is written BEFORE the request frame is handed to the link. It carries the
captured request identity (the ids of ``AI_CALL``, checked by the same formulas), the role card
of a DECISION call (its reviewed version and the SHA-256 of its text) and the hashes of the exact
core bytes (``AttemptBinding``): the market pack (``pack_sha256``), the whole pack with its
self-review as the user text embeds it (``full_pack_sha256``), each text in UTF-8, the pair of
texts (``core-text-pair-v1``, ``text_pair_sha256``) and the whole request frame, header included.
``LOCAL_REFUSAL`` is written when core ended the attempt without a validated result. It names a
closed stage and reason of its own, the handoff the stage implies and, when a response frame came
back, its SHA-256. It holds NO result, NO outcome, NO ABSTAIN, NO provider reason and NO time but
its own write time and the request's deadline. A real ``AI_CALL`` closes a BEGIN when
``AttemptBinding.mismatches`` finds nothing; an ``AI_CALL`` without a BEGIN is a fault. A BEGIN
that nothing closes (a crash or a shutdown after it) is unresolved and MAYBE SENT, never "not
sent" (``attempt_states``, which reads a journal from genesis or from the statuses carried in from
before a window, so a call that spans two daily files replays). The hashes describe the bytes core
offered to the link, not what a runner, a CLI or a model received.

Version compatibility, chosen explicitly: CALL_ATTEMPT is APPENDED to ``RecordKind`` after the 17
kinds of the first vocabulary (``RECORD_KINDS_V1``), with its own model at ``v`` 1. No existing
kind, value, order, field, record version, line format or chain formula changes. Every line written
before therefore reads back byte for byte with the same ``record_hash``, and the readers
``read_entry`` and ``verify_chain`` are the v1 readers, unchanged. A reader older than this
vocabulary refuses a CALL_ATTEMPT line as UNKNOWN_KIND at its position; it never skips it.

Owner document: the brain plan of 2026-10-15, task B4 (``brain_records``), C4 (the hash-chained
    journal, ingested by Phase 5's first migration keyed by ``record_hash``), C5 (BRAIN_ADMIN
    before the effect), section 5.3 (the ``brain.*`` verbs), section 6 (determinism, fail
    closed), tasks B7 (provider book, admin, journal), B8 (cycle, predictions, labels, scores) and
    B9 (discussion); the Phase 4 plan, task R2 (``prev_hash`` and ``record_hash`` chains);
    GLOSSARY.md 0.5 (decimal text) and 2.13 (ids); for CALL_ATTEMPT, the B8 owner integration
    contract of 2026-10-22 (the journal gap and its concrete B7 follow-up, the prompt and pack
    binding).
Filled in: the early brain (brain plan task B4, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)

from trader_domain.brain_calibration import CalibrationSnapshot
from trader_domain.brain_catalog import API_KEY_PROVIDERS, ProviderId, Role, TermsStatus
from trader_domain.brain_ensemble import (
    Candidate,
    DecisionSource,
    DiscussionOutcome,
    Diversity,
    NoDecisionReason,
    OutcomeKind,
    PoolResult,
    Skip,
    SkipReason,
    grid_value,
    pool_edge,
)
from trader_domain.brain_ids import (
    MAX_INT64,
    SHA256_PATTERN,
    AccountId,
    CycleId,
    DecisionId,
    EpisodeId,
    LabelId,
    ModelId,
    PackRef,
    PredictionId,
    RequestId,
    Sha256Hex,
    cycle_id_of,
    decision_id_of,
    episode_id_of,
    label_id_of,
    pack_ref_of,
    prediction_id_of,
    request_id_of,
)
from trader_domain.brain_outputs import (
    AbstainReason,
    DecisionAction,
    ForecastPlan,
    ForecastStatus,
    ObjectionLevel,
    PlanSide,
    RegimeView,
    Stance,
    SymbolForecast,
    Triplet,
)
from trader_domain.brain_pack import (
    MAX_PACK_SYMBOLS,
    STAT_QUANTUM,
    EvidencePack,
    MessageText,
    OutcomeClass,
    PackSymbol,
    pack_bytes,
)
from trader_domain.brain_scoring import CellScore
from trader_domain.brain_targets import (
    TARGET_VERSION,
    BarrierLabel,
    BarrierOutcome,
    DirectionLabel,
    LabelStatus,
    VoidReason,
)
from trader_domain.brain_weights import WeightSnapshot
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    Count,
    LinkFrame,
    LinkVerb,
    SchemaId,
    UtcNs,
    VersionText,
    WireCode,
    encode_frame,
)
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    loads_strict,
)

RECORD_VERSION: Final = 1
"""The ``v`` of every record; a change of a record's shape is a new version."""
GENESIS_HASH: Final = "0" * 64
"""The ``prev_hash`` of the first record of a journal (the Phase 4 records use the same)."""
MAX_LINE_BYTES: Final = 512 * 1024
"""Engineering bound, no document id: one journal line (an AI_CALL holds at most a 64 KiB answer;
written as ASCII escapes it stays far below)."""
MAX_REASON_CODES: Final = 8
"""Engineering bound, no document id: reason codes of one skipped cycle or symbol."""
MAX_ROUND: Final = 3
"""``brain_ids``: round 0 is the cycle's forecast; 1 and 2 the advisors; 3 the moderator."""
MAX_ATTEMPT: Final = 1
"""Brain plan C24: attempt 0 is the call, 1 its single repair."""
MAX_UID: Final = 2**32 - 1
"""Linux: a uid is an unsigned 32-bit number (the peer of brain.sock, SO_PEERCRED)."""
CODE_MIN_CHARS: Final = 8
CODE_MAX_CHARS: Final = 2048
"""Brain plan task B6: a pasted sign-in code is 8 to 2048 characters (only its length is kept)."""
_ENTRY_KEYS: Final = frozenset({"prev_hash", "record", "record_hash"})
_REASON_CODE: Final = r"^[A-Z]{2,8}\.[A-Z][A-Z0-9_]{1,63}$"
_DEVICE_ID: Final = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$"
_SUBJECT: Final = re.compile(r"^(prd|dec)_[0-9A-HJKMNP-TV-Z]{26}$")
_SHA256: Final = re.compile(SHA256_PATTERN)
_DIRECTIONAL: Final = frozenset({PlanSide.LONG, PlanSide.SHORT})
_VOTING_ROLES: Final = frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.FINAL})
_FORECAST_ROLES: Final = frozenset({Role.FORECASTER, Role.SCREENER})
_DISCUSSION_ROLES: Final = frozenset({Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO, Role.FINAL})


# --- vocabularies -------------------------------------------------------------------------------


class RecordKind(StrEnum):
    """The kinds of journal record (brain plan task B4)."""

    CYCLE_STARTED = "CYCLE_STARTED"
    CYCLE_SKIPPED = "CYCLE_SKIPPED"
    CYCLE_ABORTED = "CYCLE_ABORTED"
    AI_CALL = "AI_CALL"
    POOL = "POOL"
    CANDIDATE = "CANDIDATE"
    DECISION = "DECISION"
    PREDICTION = "PREDICTION"
    OUTCOME_LABEL = "OUTCOME_LABEL"
    SCORE = "SCORE"
    WEIGHT_SNAPSHOT = "WEIGHT_SNAPSHOT"
    CALIBRATION_SNAPSHOT = "CALIBRATION_SNAPSHOT"
    PROVIDER_STATE = "PROVIDER_STATE"
    BRAIN_ADMIN = "BRAIN_ADMIN"
    SECURITY_EVENT = "SECURITY_EVENT"
    DAY_ANCHOR = "DAY_ANCHOR"
    CHECKPOINT = "CHECKPOINT"
    # Appended by task B7 after the first vocabulary (RECORD_KINDS_V1): no kind above moves.
    CALL_ATTEMPT = "CALL_ATTEMPT"


RECORD_KINDS_V1: Final[tuple[RecordKind, ...]] = tuple(
    kind for kind in RecordKind if kind is not RecordKind.CALL_ATTEMPT
)
"""The 17 kinds of the first journal vocabulary (task B4), in order: every kind but CALL_ATTEMPT."""


class AbortReason(StrEnum):
    """Why an open cycle ended without its records (task B8: a restart is CRASH)."""

    CRASH = "CRASH"
    SHUTDOWN = "SHUTDOWN"
    JOURNAL_BROKEN = "JOURNAL_BROKEN"


class CheckStatus(StrEnum):
    """What core's check of an answer gave: PARSED, ABSTAIN (with a reason), or NOT_CHECKED (the
    call gave no answer, or it was a PROBE)."""

    PARSED = "PARSED"
    ABSTAIN = "ABSTAIN"
    NOT_CHECKED = "NOT_CHECKED"


class GateVerdict(StrEnum):
    """The candidate gate's verdict on one pooled symbol."""

    CANDIDATE = "CANDIDATE"
    SKIP = "SKIP"


class DecisionMode(StrEnum):
    """EARLY: a hypothetical decision of the early brain, scored and never sent (task B9)."""

    EARLY = "EARLY"


class LabelKind(StrEnum):
    """A direction label (a forecast's class) or a barrier label (a plan's barriers)."""

    DIRECTION = "DIRECTION"
    BARRIER = "BARRIER"


class ProviderBookState(StrEnum):
    """The per-account states of core's provider book (task B7)."""

    NEW = "NEW"
    CHECKING = "CHECKING"
    OK = "OK"
    OK_WARN = "OK_WARN"
    QUOTA = "QUOTA"
    SIGN_IN_NEEDED = "SIGN_IN_NEEDED"
    SIGNING_IN = "SIGNING_IN"
    ERROR = "ERROR"
    DISABLED = "DISABLED"
    NOT_INSTALLED = "NOT_INSTALLED"
    UNAVAILABLE = "UNAVAILABLE"


class DisabledReason(StrEnum):
    """Why a provider or account is DISABLED (task B7)."""

    USER = "USER"
    POLICY = "POLICY"
    BLOCKED = "BLOCKED"
    LOCKDOWN = "LOCKDOWN"
    VERSION = "VERSION"
    AUTH_METHOD = "AUTH_METHOD"
    TERMS = "TERMS"


class AdminVerb(StrEnum):
    """The ``brain.*`` write verbs of core.sock (brain plan section 5.3). Nothing else."""

    PROVIDER_ENABLE = "brain.provider.enable"
    PROVIDER_DISABLE = "brain.provider.disable"
    ACCOUNT_ADD = "brain.account.add"
    SIGNIN_START = "brain.signin.start"
    SIGNIN_CODE = "brain.signin.code"
    SIGNIN_CANCEL = "brain.signin.cancel"
    ACCOUNT_ACTIVATE = "brain.account.activate"
    ACCOUNT_SIGNOUT = "brain.account.signout"
    ACCOUNT_REMOVE = "brain.account.remove"
    TEST = "brain.test"
    ROLES_SET = "brain.roles.set"
    CYCLE_SET = "brain.cycle.set"
    CLI_ACTIVATE = "brain.cli.activate"


class SwitchReason(StrEnum):
    """Why the user switched a provider's active account (task B7, C13)."""

    BLOCKED = "BLOCKED"
    SIGNED_OUT = "SIGNED_OUT"
    PLAN_CHANGE = "PLAN_CHANGE"
    REPLACED = "REPLACED"
    OTHER = "OTHER"


class SecurityEventKind(StrEnum):
    """The security events of the brain (sections 3.1, 5.2, 5.3; tasks B6, B7)."""

    PEER_REFUSED = "PEER_REFUSED"
    UNSOLICITED_RESULT = "UNSOLICITED_RESULT"
    FRAME_REFUSED = "FRAME_REFUSED"
    FRAME_RATE_EXCEEDED = "FRAME_RATE_EXCEEDED"
    SECRET_IN_PROMPT = "SECRET_IN_PROMPT"  # noqa: S105 - an event name, not a secret
    LOCKDOWN_VIOLATION = "LOCKDOWN_VIOLATION"
    SIGNIN_URL_REFUSED = "SIGNIN_URL_REFUSED"
    PASSWORD_PROMPT_REFUSED = "PASSWORD_PROMPT_REFUSED"  # noqa: S105 - an event name
    UNEXPECTED_PROMPT = "UNEXPECTED_PROMPT"
    JOURNAL_BROKEN = "JOURNAL_BROKEN"


# --- field types --------------------------------------------------------------------------------


def _on_grid(value: Decimal) -> Decimal:
    if value != value.quantize(STAT_QUANTUM):
        raise ValueError("a share or probability has at most 9 decimal places")
    return value


def _unit(value: Decimal) -> Decimal:
    if not 0 <= value <= 1:
        raise ValueError("a share or probability is in 0..1")
    return value


GridDecimal = Annotated[Decimal, Field(allow_inf_nan=False), AfterValidator(_on_grid)]
"""A statistic on the 1E-9 grid (brain plan section 6)."""
Share = Annotated[GridDecimal, AfterValidator(_unit)]
"""A probability or a share: 0..1 on the 1E-9 grid."""
Triple = tuple[Share, Share, Share]
"""Up, flat and down."""
ExchMs = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
ReasonCode = Annotated[StrictStr, Field(pattern=_REASON_CODE)]
"""A ``DOMAIN.CODE`` reason (``NTC.STALE_MARKET_DATA``, ``PROV.DISABLED``)."""
DeviceId = Annotated[StrictStr, Field(pattern=_DEVICE_ID)]
HorizonS = Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
RoundNo = Annotated[StrictInt, Field(ge=0, le=MAX_ROUND)]
AttemptNo = Annotated[StrictInt, Field(ge=0, le=MAX_ATTEMPT)]


def _sums_to_one(values: Sequence[Decimal], what: str) -> None:
    if sum(values, Decimal(0)) != 1:
        raise ValueError(f"{what} sum to 1")


def _sorted_unique(values: Sequence[str], what: str) -> None:
    if list(values) != sorted(set(values)):
        raise ValueError(f"{what} are unique and sorted")


# --- the record base ----------------------------------------------------------------------------


class RecordModel(BaseModel):
    """Base of every record and record part: frozen, strict, no unknown field, no float."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class BrainRecord(RecordModel):
    """Base of every journal record: its kind, the record version and when it was written."""

    kind: RecordKind
    v: Literal[1] = RECORD_VERSION
    at_utc_ns: UtcNs

    def body(self) -> dict[str, object]:
        """The record as canonical-JSON-ready data (what the chain hashes)."""
        return self.model_dump(mode="python")


# --- cycles -------------------------------------------------------------------------------------


class CycleStartedRecord(BrainRecord):
    """A cycle started: its boundary, its pack and the brains asked to forecast."""

    kind: Literal[RecordKind.CYCLE_STARTED] = RecordKind.CYCLE_STARTED
    cycle_id: CycleId
    boundary_exch_ms: ExchMs
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    symbols: Annotated[tuple[PackSymbol, ...], Field(min_length=1, max_length=MAX_PACK_SYMBOLS)]
    providers: Annotated[tuple[ProviderId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.cycle_id != cycle_id_of(self.boundary_exch_ms):
            raise ValueError("cycle_id is not the id of the boundary")
        if self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("pack_ref is not the short reference of pack_sha256")
        _sorted_unique(self.symbols, "symbols")
        _sorted_unique([provider.value for provider in self.providers], "providers")
        if any(provider in API_KEY_PROVIDERS for provider in self.providers):
            raise ValueError("a reserved API-key adapter never forecasts")
        return self


class CycleSkippedRecord(BrainRecord):
    """A symbol (or, ``symbol`` None, the whole cycle) skipped before any call, and why."""

    kind: Literal[RecordKind.CYCLE_SKIPPED] = RecordKind.CYCLE_SKIPPED
    cycle_id: CycleId
    boundary_exch_ms: ExchMs
    symbol: PackSymbol | None
    reason_codes: Annotated[
        tuple[ReasonCode, ...], Field(min_length=1, max_length=MAX_REASON_CODES)
    ]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.cycle_id != cycle_id_of(self.boundary_exch_ms):
            raise ValueError("cycle_id is not the id of the boundary")
        _sorted_unique(self.reason_codes, "reason_codes")
        return self


class CycleAbortedRecord(BrainRecord):
    """An open cycle that ended without its records (a restart is CRASH)."""

    kind: Literal[RecordKind.CYCLE_ABORTED] = RecordKind.CYCLE_ABORTED
    cycle_id: CycleId
    reason: AbortReason


# --- calls --------------------------------------------------------------------------------------


class AiCallRecord(BrainRecord):
    """One call to one brain: the request's facts, the runner's result and core's check of it.

    The prompt itself is not kept, only its digest (``prompt_sha256``); the answer is kept as the
    CLI gave it (``result.output_json``).
    """

    kind: Literal[RecordKind.AI_CALL] = RecordKind.AI_CALL
    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    role: Role
    purpose: CallPurpose
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex | None
    pack_ref: PackRef | None
    prompt_sha256: Sha256Hex
    deadline_utc_ns: UtcNs
    result: BrainCallResult
    check: CheckStatus
    check_reason: BrainReason | None
    check_message: MessageText | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.result.request_id != self.request_id:
            raise ValueError("the result belongs to another request")
        self._scope_holds()
        if (self.purpose is CallPurpose.DECISION) != (self.pack_sha256 is not None):
            raise ValueError("a DECISION call names its pack; a PROBE call has none")
        if (self.pack_sha256 is None) != (self.pack_ref is None) or (
            self.pack_sha256 is not None and self.pack_ref != pack_ref_of(self.pack_sha256)
        ):
            raise ValueError("pack_ref is the short reference of pack_sha256")
        self._check_holds()
        return self

    def _scope_holds(self) -> None:
        in_episode = self.role in _DISCUSSION_ROLES
        if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):
            raise ValueError("a discussion call names its episode and symbol; a forecast none")
        if self.episode_id is not None and self.symbol is not None:
            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):
                raise ValueError("episode_id is not the id of the cycle and symbol")
            if self.round_no == 0:
                raise ValueError("a discussion call is in round 1, 2 or 3")
        elif self.round_no != 0:
            raise ValueError("a forecast call is round 0")
        scope = self.episode_id if self.episode_id is not None else self.cycle_id
        expected = request_id_of(
            scope, self.role, self.result.provider_id, self.attempt, round_no=self.round_no
        )
        if self.request_id != expected:
            raise ValueError("request_id is not the id of its scope, role, provider and attempt")

    def _check_holds(self) -> None:
        answered = self.result.outcome is CallOutcome.OK and self.purpose is CallPurpose.DECISION
        if (self.check is CheckStatus.NOT_CHECKED) == answered:
            raise ValueError("an answer of a DECISION call is checked; nothing else is")
        if self.check is CheckStatus.ABSTAIN:
            if self.check_reason is None:
                raise ValueError("a check that abstains names its reason")
        elif self.check_reason is not None or self.check_message is not None:
            raise ValueError("only a check that abstains has a reason and a message")


# --- call attempts (task B7) --------------------------------------------------------------------

TEXT_PAIR_SCHEME: Final = "core-text-pair-v1"
"""The scheme of ``text_pair_sha256``, defined from task B7 on (the B8 owner contract, prompt and
pack binding). It never reinterprets an older ``prompt_sha256``."""


def text_pair_sha256(system_text: str, user_text: str) -> str:
    """``core-text-pair-v1``: the SHA-256 of the canonical JSON of ``{"system_text": s,
    "user_text": u}``, over the exact texts (no newline or Unicode normalisation).

    Raises:
        TypeError: a text is not a ``str``.
        canonical_json.CanonicalJsonError: a text cannot be written as canonical JSON.
    """
    texts: tuple[object, object] = (system_text, user_text)
    if not all(type(text) is str for text in texts):
        raise TypeError("the texts are str")
    return canonical_sha256({"system_text": system_text, "user_text": user_text})


class AttemptEvent(StrEnum):
    """The two events of a CALL_ATTEMPT."""

    BEGIN = "BEGIN"
    """Written before the request frame is handed to the link."""
    LOCAL_REFUSAL = "LOCAL_REFUSAL"
    """Written when core ended the attempt without a validated result."""


class AttemptStage(StrEnum):
    """Where core's one-attempt owner stopped (a LOCAL_REFUSAL names it), in attempt order."""

    ADMISSION = "ADMISSION"
    """Before BEGIN: nothing was begun and nothing was handed off."""
    PRE_HANDOFF = "PRE_HANDOFF"
    """After BEGIN, before the link was invoked: nothing was handed off."""
    EXCHANGE = "EXCHANGE"
    """The link was invoked and no complete response was accepted from it."""
    RESPONSE = "RESPONSE"
    """A complete response came back and core refused it."""
    CLEANUP = "CLEANUP"
    """After the handoff, cancelling or finishing the request failed: no result is released."""


class AttemptReason(StrEnum):
    """Why core refused an attempt itself: a closed set of its own. It is never a provider reason
    (``BrainReason``), an outcome (``CallOutcome``) or a check (``CheckStatus``)."""

    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    """The request id was already used: nothing of this use is handed off."""
    DEADLINE_EXHAUSTED = "DEADLINE_EXHAUSTED"
    """The remaining time was read and no time is left for a handoff once the margin of C9 is kept
    (core picks no new number). Only a real exhaustion: a failed read is DEADLINE_UNREADABLE."""
    DEADLINE_UNREADABLE = "DEADLINE_UNREADABLE"
    """The remaining time of the request could not be read (the deadline port failed or gave no
    integer): nothing is claimed about the deadline, and a response that came back is not
    checked."""
    TIMING_INVALID = "TIMING_INVALID"
    """The supplied C9 timing values (role timeout, cloud ceiling, margin) are malformed: no time
    budget exists, so nothing is begun."""
    LINK_FAILED = "LINK_FAILED"
    """The link failed while it held the request frame, or handed back something that is not
    bytes."""
    NO_RESPONSE = "NO_RESPONSE"
    """The time of the attempt ran out with no complete response."""
    RESPONSE_AFTER_DEADLINE = "RESPONSE_AFTER_DEADLINE"
    """The response came back after the deadline; it is not checked."""
    FRAME_REFUSED = "FRAME_REFUSED"
    """The response bytes are not one ``call.result`` frame within the caps."""
    RESULT_REFUSED = "RESULT_REFUSED"
    """The ``call.result`` is not this request's result: its identity, its chronology or the
    checker's contract refused it. A parser ABSTAIN is a checked answer (``AI_CALL``), not this."""
    CLEANUP_FAILED = "CLEANUP_FAILED"
    """Cancelling or finishing the request at the link failed."""


class Handoff(StrEnum):
    """Whether core invoked the link with the request frame; the stage decides it."""

    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    """The frame never reached the link: the request was not sent."""
    ATTEMPTED = "ATTEMPTED"
    """The link was invoked: the request MAYBE reached the runner, the CLI and the model."""


_S = AttemptStage
_A = AttemptReason

ATTEMPT_REASONS: Final[Mapping[AttemptStage, frozenset[AttemptReason]]] = MappingProxyType(
    {
        _S.ADMISSION: frozenset(
            {_A.DUPLICATE_REQUEST, _A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE, _A.TIMING_INVALID}
        ),
        _S.PRE_HANDOFF: frozenset({_A.DEADLINE_EXHAUSTED, _A.DEADLINE_UNREADABLE}),
        _S.EXCHANGE: frozenset({_A.LINK_FAILED, _A.NO_RESPONSE}),
        _S.RESPONSE: frozenset(
            {
                _A.RESPONSE_AFTER_DEADLINE,
                _A.DEADLINE_UNREADABLE,
                _A.FRAME_REFUSED,
                _A.RESULT_REFUSED,
            }
        ),
        _S.CLEANUP: frozenset({_A.CLEANUP_FAILED}),
    }
)
"""The reasons a refusal at each stage may name; a stage without a row is a test failure."""
HANDOFF_OF_STAGE: Final[Mapping[AttemptStage, Handoff]] = MappingProxyType(
    {
        _S.ADMISSION: Handoff.NOT_ATTEMPTED,
        _S.PRE_HANDOFF: Handoff.NOT_ATTEMPTED,
        _S.EXCHANGE: Handoff.ATTEMPTED,
        _S.RESPONSE: Handoff.ATTEMPTED,
        _S.CLEANUP: Handoff.ATTEMPTED,
    }
)
"""The handoff each stage implies: from EXCHANGE on, the request MAYBE was sent."""
_RESPONSE_STAGES: Final = frozenset({_S.RESPONSE, _S.CLEANUP})
"""The stages after which a complete response frame may have come back (RESPONSE: always)."""


_CARD_PARTS: Final = 2
"""A role card is offered as (version, exact text)."""


def _role_card(card: object) -> tuple[str, str] | None:
    if card is None:
        return None
    if (
        type(card) is not tuple
        or len(card) != _CARD_PARTS
        or not all(type(item) is str for item in card)
    ):
        raise TypeError("card is (version, exact card text) or None")
    return (card[0], card[1])


class AttemptBinding(RecordModel):
    """The captured identity of one call and the hashes of the exact core bytes behind it.

    The ids are those of ``AI_CALL``, checked by the same formulas; ``provider_id``,
    ``account_id`` and ``model_id`` are the ones selected for the request. A DECISION call names
    the reviewed role card its system text holds (``card_version``, ``card_sha256``); a PROBE
    has none. The hashes describe the bytes core offered to the link, not what a runner, a CLI or
    a model received.
    """

    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    role: Role
    purpose: CallPurpose
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    deadline_utc_ns: UtcNs
    """The request's own deadline (``BrainCallRequest.deadline_utc_ns``), as captured."""
    card_version: VersionText | None
    """The reviewed version of the role card (the B8 prompt binding's ``card_version``)."""
    card_sha256: Sha256Hex | None
    """The SHA-256 of the exact role card text in UTF-8 (the B8 prompt binding's ``card_sha256``,
    the paired evaluation's ``role_card_sha256``)."""
    pack_sha256: Sha256Hex | None
    """The market pack (``EvidencePack.content_sha256``), as the request names it."""
    pack_ref: PackRef | None
    full_pack_sha256: Sha256Hex | None
    """SHA-256 of ``pack_bytes``: the whole pack, self-review included, as the user text embeds
    it."""
    system_text_sha256: Sha256Hex
    user_text_sha256: Sha256Hex
    """The SHA-256 of each exact text in UTF-8."""
    text_pair_scheme: Literal["core-text-pair-v1"] = TEXT_PAIR_SCHEME
    text_pair_sha256: Sha256Hex
    """``text_pair_sha256`` of the two texts (``TEXT_PAIR_SCHEME``)."""
    request_frame_sha256: Sha256Hex
    """The SHA-256 of the exact frame handed to the link: the 4-byte header and the payload."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        in_episode = self.role in _DISCUSSION_ROLES
        if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):
            raise ValueError("a discussion call names its episode and symbol; a forecast none")
        if self.episode_id is not None and self.symbol is not None:
            if self.episode_id != episode_id_of(self.cycle_id, self.symbol):
                raise ValueError("episode_id is not the id of the cycle and symbol")
            if self.round_no == 0:
                raise ValueError("a discussion call is in round 1, 2 or 3")
        elif self.round_no != 0:
            raise ValueError("a forecast call is round 0")
        scope = self.episode_id if self.episode_id is not None else self.cycle_id
        expected = request_id_of(
            scope, self.role, self.provider_id, self.attempt, round_no=self.round_no
        )
        if self.request_id != expected:
            raise ValueError("request_id is not the id of its scope, role, provider and attempt")
        decision = self.purpose is CallPurpose.DECISION
        named = (self.pack_sha256, self.pack_ref, self.full_pack_sha256)
        if any((item is not None) != decision for item in named):
            raise ValueError("a DECISION call names its market pack, pack_ref and full pack")
        if self.pack_sha256 is not None and self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("pack_ref is not the short reference of pack_sha256")
        if any((item is not None) != decision for item in (self.card_version, self.card_sha256)):
            raise ValueError("a DECISION call names its role card version and hash; a PROBE none")
        return self

    @classmethod
    def of_call(  # noqa: PLR0913 - the offered bytes and the scope the request does not carry
        cls,
        request: BrainCallRequest,
        frame: bytes,
        pack: EvidencePack | None,
        *,
        card: tuple[str, str] | None,
        provider_id: ProviderId,
        symbol: str | None,
        round_no: int,
        attempt: int,
    ) -> Self:
        """The binding of ``request`` as handed to the link in ``frame``, on ``pack`` and ``card``.

        ``frame`` is exactly what ``encode_frame`` writes for ``request`` (``call.request`` for a
        DECISION, ``probe.canary`` for a PROBE). ``pack`` is the pack the request names, and its
        ``pack_bytes`` are in the user text (None for a PROBE). ``card`` is the reviewed role card
        as (version, exact text), and that text is in the system text (None for a PROBE). Every
        hash is computed here from those bytes, never supplied by the caller.

        Raises:
            TypeError: ``request``, ``frame``, ``pack`` or ``card`` is not of its exact type.
            ValueError: the frame is not the request's, the pack is not the one it names and its
                user text embeds, the card is not in its system text, or an id is malformed.
            pydantic.ValidationError: a field breaks a rule.
            brain_wire.FrameError: the request is too large for one frame.
        """
        offered: tuple[object, object, object] = (request, frame, pack)
        if type(offered[0]) is not BrainCallRequest or type(offered[1]) is not bytes:
            raise TypeError("request is a BrainCallRequest and frame its bytes")
        if offered[2] is not None and type(offered[2]) is not EvidencePack:
            raise TypeError("pack is an EvidencePack or None")
        held = _role_card(card)
        decision = request.purpose is CallPurpose.DECISION
        verb = LinkVerb.CALL_REQUEST if decision else LinkVerb.PROBE_CANARY
        if frame != encode_frame(LinkFrame(verb, request)):
            raise ValueError("frame is not the frame of the request")
        whole = None if pack is None else pack_bytes(pack)
        if (pack is None) == decision or (
            pack is not None
            and whole is not None
            and (
                pack.content_sha256() != request.pack_sha256
                or pack.pack_ref != request.pack_ref
                or whole.decode("ascii") not in request.user_text
            )
        ):
            raise ValueError("pack is not the pack the request names and its user text embeds")
        if (held is None) == decision or (
            held is not None and (not held[1] or held[1] not in request.system_text)
        ):
            raise ValueError("card is not the role card its system text holds")
        return cls(
            request_id=request.request_id,
            cycle_id=request.cycle_id,
            episode_id=None if symbol is None else episode_id_of(request.cycle_id, symbol),
            symbol=symbol,
            role=request.role,
            purpose=request.purpose,
            round_no=round_no,
            attempt=attempt,
            output_schema_id=request.output_schema_id,
            provider_id=provider_id,
            account_id=request.account_id,
            model_id=request.model_id,
            deadline_utc_ns=request.deadline_utc_ns,
            card_version=None if held is None else held[0],
            card_sha256=None if held is None else hashlib.sha256(held[1].encode()).hexdigest(),
            pack_sha256=request.pack_sha256,
            pack_ref=request.pack_ref,
            full_pack_sha256=None if whole is None else hashlib.sha256(whole).hexdigest(),
            system_text_sha256=hashlib.sha256(request.system_text.encode("utf-8")).hexdigest(),
            user_text_sha256=hashlib.sha256(request.user_text.encode("utf-8")).hexdigest(),
            text_pair_sha256=text_pair_sha256(request.system_text, request.user_text),
            request_frame_sha256=hashlib.sha256(frame).hexdigest(),
        )

    def mismatches(self, call: AiCallRecord) -> tuple[str, ...]:
        """The fields in which ``call`` is not the result of this attempt; empty: it closes it.

        A real AI_CALL closes a BEGIN when it names the same request, cycle, episode, symbol, role,
        purpose, round, attempt, schema, market pack and deadline, the selected provider, account
        and model, and when its ``prompt_sha256`` is this ``text_pair_sha256``: an AI_CALL that
        closes a BEGIN carries the core-text-pair-v1 hash. The role card is not compared: an
        AI_CALL does not name it (the BEGIN does).

        Raises:
            TypeError: ``call`` is not an ``AiCallRecord``.
        """
        given: object = call
        if type(given) is not AiCallRecord:
            raise TypeError("call is an AiCallRecord")
        pairs: dict[str, tuple[object, object]] = {
            "request_id": (self.request_id, call.request_id),
            "cycle_id": (self.cycle_id, call.cycle_id),
            "episode_id": (self.episode_id, call.episode_id),
            "symbol": (self.symbol, call.symbol),
            "role": (self.role, call.role),
            "purpose": (self.purpose, call.purpose),
            "round_no": (self.round_no, call.round_no),
            "attempt": (self.attempt, call.attempt),
            "output_schema_id": (self.output_schema_id, call.output_schema_id),
            "pack_sha256": (self.pack_sha256, call.pack_sha256),
            "pack_ref": (self.pack_ref, call.pack_ref),
            "deadline_utc_ns": (self.deadline_utc_ns, call.deadline_utc_ns),
            "provider_id": (self.provider_id, call.result.provider_id),
            "account_id": (self.account_id, call.result.account_id),
            "model_id": (self.model_id, call.result.model),
            "text_pair_sha256": (self.text_pair_sha256, call.prompt_sha256),
        }
        return tuple(name for name, (mine, theirs) in pairs.items() if mine != theirs)


class CallAttemptRecord(BrainRecord):
    """One event of a call that core owns (task B7): BEGIN before the handoff, or LOCAL_REFUSAL.

    BEGIN holds the binding only. LOCAL_REFUSAL holds the same binding, its stage and reason, the
    handoff the stage implies, and the SHA-256 of the complete response frame when one came back
    (RESPONSE: always; CLEANUP: when one did). Neither holds a ``BrainCallResult``, an outcome, an
    ABSTAIN, a provider reason, an answer, or a time other than ``at_utc_ns`` (when core wrote the
    record, from the caller's injected clock) and the request's captured deadline. A journal
    failure is never a LOCAL_REFUSAL: the journal that failed cannot record it (JOURNAL_BROKEN),
    and the attempt stays what the journal holds.
    """

    kind: Literal[RecordKind.CALL_ATTEMPT] = RecordKind.CALL_ATTEMPT
    event: AttemptEvent
    binding: AttemptBinding
    stage: AttemptStage | None
    reason: AttemptReason | None
    handoff: Handoff | None
    response_frame_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        refusal = (self.stage, self.reason, self.handoff)
        if self.event is AttemptEvent.BEGIN:
            if any(item is not None for item in (*refusal, self.response_frame_sha256)):
                raise ValueError("a BEGIN holds the binding only")
            return self
        if self.stage is None or self.reason is None or self.handoff is None:
            raise ValueError("a LOCAL_REFUSAL names its stage, reason and handoff")
        if self.reason not in ATTEMPT_REASONS[self.stage]:
            raise ValueError("the reason is not one of its stage")
        if self.handoff is not HANDOFF_OF_STAGE[self.stage]:
            raise ValueError("the handoff is the one its stage implies")
        answered = self.response_frame_sha256 is not None
        if (self.stage is AttemptStage.RESPONSE and not answered) or (
            answered and self.stage not in _RESPONSE_STAGES
        ):
            raise ValueError("a RESPONSE refusal, and a CLEANUP one, hashes the response frame")
        return self

    @classmethod
    def begin(cls, binding: AttemptBinding, *, at_utc_ns: int) -> Self:
        """The BEGIN of ``binding``, written before the frame is handed to the link.

        Raises:
            pydantic.ValidationError: a field breaks a rule.
        """
        return cls(
            at_utc_ns=at_utc_ns,
            event=AttemptEvent.BEGIN,
            binding=binding,
            stage=None,
            reason=None,
            handoff=None,
            response_frame_sha256=None,
        )

    @classmethod
    def refusal(
        cls,
        binding: AttemptBinding,
        stage: AttemptStage,
        reason: AttemptReason,
        *,
        at_utc_ns: int,
        response_frame: bytes | None = None,
    ) -> Self:
        """The LOCAL_REFUSAL of ``binding`` at ``stage``; its handoff is the one the stage implies.

        ``response_frame`` is the complete frame that came back, exactly as the link handed it
        back (RESPONSE: always; CLEANUP: when one did; otherwise None); its SHA-256 is computed
        here, never supplied by the caller.

        Raises:
            TypeError: ``response_frame`` is neither ``bytes`` nor None.
            pydantic.ValidationError: a field breaks a rule.
        """
        given: object = response_frame
        if given is not None and type(given) is not bytes:
            raise TypeError("response_frame is the bytes that came back, or None")
        return cls(
            at_utc_ns=at_utc_ns,
            event=AttemptEvent.LOCAL_REFUSAL,
            binding=binding,
            stage=stage,
            reason=reason,
            handoff=HANDOFF_OF_STAGE.get(stage),
            response_frame_sha256=(
                None if response_frame is None else hashlib.sha256(response_frame).hexdigest()
            ),
        )


# --- the pool, the gate and the decision ----------------------------------------------------------


class PoolMemberView(RecordModel):
    """One provider of a pool as recorded (``PoolResult.view``)."""

    provider: ProviderId
    models: Annotated[tuple[ModelId, ...], Field(min_length=1)]
    accounts: Annotated[tuple[AccountId, ...], Field(min_length=1)]
    weight: Share
    probs: Triple

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique(self.models, "models")
        _sorted_unique(self.accounts, "accounts")
        _sums_to_one(self.probs, "probs")
        return self


class PoolView(RecordModel):
    """A pool as recorded: exactly the canonical view of ``brain_ensemble.PoolResult``."""

    schema_id: Literal["brain.pool.v1"]
    pack_ref: PackRef
    symbol: PackSymbol
    horizon_s: HorizonS
    w_clim: Annotated[Decimal, Field(allow_inf_nan=False, ge=0, le=1)]
    clim: Triple
    members: tuple[PoolMemberView, ...]
    unweighted: Share
    clim_share: Share
    probs: Triple
    ok_voters: Annotated[StrictInt, Field(ge=0)]
    quorum_met: StrictBool
    diversity: Diversity

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique([member.provider.value for member in self.members], "members")
        _sums_to_one(self.clim, "clim")
        _sums_to_one(self.probs, "probs")
        _sums_to_one([*(member.weight for member in self.members), self.unweighted], "weights")
        if self.ok_voters != len(self.members):
            raise ValueError("ok_voters counts the members")
        return self


class PoolRecord(BrainRecord):
    """The pool of one (cycle, symbol, horizon) and its hash."""

    kind: Literal[RecordKind.POOL] = RecordKind.POOL
    cycle_id: CycleId
    pool: PoolView
    pool_sha256: Sha256Hex

    @model_validator(mode="after")
    def _hashed(self) -> Self:
        if canonical_sha256(self.pool.model_dump(mode="python")) != self.pool_sha256:
            raise ValueError("pool_sha256 is not the hash of the pool")
        return self

    @classmethod
    def of(cls, result: PoolResult, *, cycle_id: str, at_utc_ns: int) -> Self:
        """The record of ``result``.

        Raises:
            pydantic.ValidationError: a field breaks a rule.
        """
        view = PoolView.model_validate_json(canonical_bytes(result.view()))
        return cls(at_utc_ns=at_utc_ns, cycle_id=cycle_id, pool=view, pool_sha256=result.sha256())


class CandidateRecord(BrainRecord):
    """The candidate gate's verdict on one pooled symbol (the edge is beyond climatology)."""

    kind: Literal[RecordKind.CANDIDATE] = RecordKind.CANDIDATE
    cycle_id: CycleId
    episode_id: EpisodeId | None
    pack_ref: PackRef
    symbol: PackSymbol
    horizon_s: HorizonS
    pool_sha256: Sha256Hex
    verdict: GateVerdict
    skip_reason: SkipReason | None
    side: PlanSide | None
    edge: Annotated[GridDecimal, Field(ge=-2, le=2)]
    diversity: Diversity

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        chosen = self.verdict is GateVerdict.CANDIDATE
        if chosen != (self.episode_id is not None) or chosen != (self.skip_reason is None):
            raise ValueError("a CANDIDATE has an episode and no skip reason; a SKIP the reverse")
        if chosen and self.side not in _DIRECTIONAL:
            raise ValueError("a CANDIDATE has the side LONG or SHORT")
        if not chosen and self.side is not None:
            raise ValueError("a SKIP has no side")
        if self.episode_id is not None and self.episode_id != episode_id_of(
            self.cycle_id, self.symbol
        ):
            raise ValueError("episode_id is not the id of the cycle and symbol")
        return self

    @classmethod
    def of(
        cls, result: PoolResult, verdict: Candidate | Skip, *, cycle_id: str, at_utc_ns: int
    ) -> Self:
        """The record of the gate's ``verdict`` on ``result``.

        Raises:
            ValueError: the candidate is about another pool.
            pydantic.ValidationError: a field breaks a rule.
        """
        subject = result.subject
        if isinstance(verdict, Candidate) and verdict.pool_sha256 != result.sha256():
            raise ValueError("the candidate belongs to another pool")
        chosen = isinstance(verdict, Candidate)
        return cls(
            at_utc_ns=at_utc_ns,
            cycle_id=cycle_id,
            episode_id=episode_id_of(cycle_id, subject.symbol) if chosen else None,
            pack_ref=subject.pack_ref,
            symbol=subject.symbol,
            horizon_s=subject.horizon_s,
            pool_sha256=result.sha256(),
            verdict=GateVerdict.CANDIDATE if chosen else GateVerdict.SKIP,
            skip_reason=verdict.reason if isinstance(verdict, Skip) else None,
            side=verdict.side if isinstance(verdict, Candidate) else None,
            edge=grid_value(pool_edge(result)),
            diversity=result.diversity,
        )


class VoteView(RecordModel):
    """One counted answer of a discussion as recorded: structured fields only."""

    role: Role
    provider: ProviderId
    account_id: AccountId
    request_id: RequestId
    stance: Stance | None
    objection_level: ObjectionLevel | None
    structured_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        advisor = self.role is not Role.FINAL
        if advisor != (self.stance is not None) or advisor != (self.objection_level is not None):
            raise ValueError("an advisor's vote has a stance and an objection level; FINAL none")
        if self.stance is Stance.ABSTAIN:
            raise ValueError("an ABSTAIN is absent, never a recorded vote")
        if self.role not in _VOTING_ROLES:
            raise ValueError("a vote is a BULL, BEAR, RISK or FINAL answer")
        return self


class OutcomeView(RecordModel):
    """A discussion's outcome as recorded: exactly ``DiscussionOutcome.view``."""

    pack_ref: PackRef
    symbol: PackSymbol
    kind: OutcomeKind
    action: DecisionAction | None
    source: DecisionSource | None
    reason: NoDecisionReason | None
    final: VoteView | None
    votes: tuple[VoteView, ...]
    blocking: tuple[RequestId, ...]
    relieved_by: RequestId | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        decided = self.kind is OutcomeKind.DECIDED
        filled = (self.action, self.source, self.final)
        if decided != all(item is not None for item in filled) or decided == (
            self.reason is not None
        ):
            raise ValueError(
                "DECIDED has an action, a source and a FINAL vote; NO_DECISION a reason"
            )
        if not decided and (self.votes or self.blocking or self.relieved_by is not None):
            raise ValueError("NO_DECISION records no vote and no veto")
        if self.final is not None and self.final.role is not Role.FINAL:
            raise ValueError("the final vote is the FINAL answer")
        if any(vote.role is Role.FINAL for vote in self.votes):
            raise ValueError("the votes are the advisors' answers")
        vetoed = bool(self.blocking) and self.relieved_by is None
        if decided and vetoed != (self.source is DecisionSource.SYSTEM):
            raise ValueError("a standing BLOCKING objection, and only it, is the SYSTEM's NO_TRADE")
        if self.source is DecisionSource.SYSTEM and self.action is not DecisionAction.NO_TRADE:
            raise ValueError("the risk veto gives NO_TRADE")
        return self


class DecisionRecord(BrainRecord):
    """The outcome of one discussion (mode EARLY: a hypothetical decision, scored, never sent)."""

    kind: Literal[RecordKind.DECISION] = RecordKind.DECISION
    decision_id: DecisionId
    episode_id: EpisodeId
    cycle_id: CycleId
    mode: DecisionMode
    outcome: OutcomeView
    outcome_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.episode_id != episode_id_of(self.cycle_id, self.outcome.symbol):
            raise ValueError("episode_id is not the id of the cycle and symbol")
        if self.decision_id != decision_id_of(self.episode_id):
            raise ValueError("decision_id is not the id of the episode")
        if canonical_sha256(self.outcome.model_dump(mode="python")) != self.outcome_sha256:
            raise ValueError("outcome_sha256 is not the hash of the outcome")
        return self

    @classmethod
    def of(
        cls,
        outcome: DiscussionOutcome,
        *,
        cycle_id: str,
        at_utc_ns: int,
        mode: DecisionMode = DecisionMode.EARLY,
    ) -> Self:
        """The record of ``outcome`` in cycle ``cycle_id``.

        Raises:
            pydantic.ValidationError: a field breaks a rule.
        """
        episode = episode_id_of(cycle_id, outcome.symbol)
        return cls(
            at_utc_ns=at_utc_ns,
            decision_id=decision_id_of(episode),
            episode_id=episode,
            cycle_id=cycle_id,
            mode=mode,
            outcome=OutcomeView.model_validate_json(canonical_bytes(outcome.view())),
            outcome_sha256=outcome.sha256(),
        )


# --- predictions and labels -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ForecastCall:
    """The facts of one forecast call that every PREDICTION of its answer carries."""

    cycle_id: str
    request_id: str
    provider: ProviderId
    account_id: str
    model_id: str
    role: Role
    pack_ref: str
    as_of_exch_ms: int
    receipt_exch_ms: int


class PredictionRecord(BrainRecord):
    """One forecast row of one brain, structured fields only (task B8 labels and scores it).

    An ABSTAIN row has NO probabilities, confidence, regime or plan: it is never a direction.
    """

    kind: Literal[RecordKind.PREDICTION] = RecordKind.PREDICTION
    prediction_id: PredictionId
    cycle_id: CycleId
    request_id: RequestId
    symbol: PackSymbol
    provider: ProviderId
    account_id: AccountId
    model_id: ModelId
    role: Role
    pack_ref: PackRef
    as_of_exch_ms: ExchMs
    receipt_exch_ms: ExchMs
    status: ForecastStatus
    abstain_reason: AbstainReason
    h1: Triplet | None
    h4: Triplet | None
    confidence_pct: Annotated[StrictInt, Field(ge=0, le=100)] | None
    regime_view: RegimeView | None
    plan: ForecastPlan | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.role not in _FORECAST_ROLES:
            raise ValueError("a prediction is a FORECASTER or SCREENER row")
        expected = prediction_id_of(
            self.cycle_id, self.symbol, self.provider, self.model_id, self.role
        )
        if self.prediction_id != expected:
            raise ValueError("prediction_id is not the id of its cycle, symbol, provider and role")
        requests = {
            request_id_of(self.cycle_id, self.role, self.provider, attempt)
            for attempt in range(MAX_ATTEMPT + 1)
        }
        if self.request_id not in requests:
            raise ValueError("request_id is not a forecast call of this provider in this cycle")
        if self.receipt_exch_ms < self.as_of_exch_ms:
            raise ValueError("the answer was received before the pack's as_of")
        forecast = self.status is ForecastStatus.FORECAST
        given = [part is not None for part in (self.h1, self.h4, self.confidence_pct)]
        given += [self.regime_view is not None, self.plan is not None]
        if given != [forecast] * len(given):
            raise ValueError("a FORECAST row has all its parts; an ABSTAIN row none of them")
        if forecast == (self.abstain_reason is not AbstainReason.NONE):
            raise ValueError("an ABSTAIN row names its reason; a FORECAST row has NONE")
        return self

    @classmethod
    def of_row(cls, row: SymbolForecast, call: ForecastCall, *, at_utc_ns: int) -> Self:
        """The record of one parsed forecast row (its free text is not kept).

        Raises:
            pydantic.ValidationError: a field breaks a rule.
        """
        forecast = row.status is ForecastStatus.FORECAST
        return cls(
            at_utc_ns=at_utc_ns,
            prediction_id=prediction_id_of(
                call.cycle_id, row.symbol, call.provider, call.model_id, call.role
            ),
            cycle_id=call.cycle_id,
            request_id=call.request_id,
            symbol=row.symbol,
            provider=call.provider,
            account_id=call.account_id,
            model_id=call.model_id,
            role=call.role,
            pack_ref=call.pack_ref,
            as_of_exch_ms=call.as_of_exch_ms,
            receipt_exch_ms=call.receipt_exch_ms,
            status=row.status,
            abstain_reason=row.abstain_reason,
            h1=row.h1 if forecast else None,
            h4=row.h4 if forecast else None,
            confidence_pct=row.confidence_pct if forecast else None,
            regime_view=row.regime_view if forecast else None,
            plan=row.plan if forecast else None,
        )


class DirectionPart(RecordModel):
    """The direction label's facts (``brain_targets.DirectionLabel``)."""

    outcome: OutcomeClass | None
    log_return: GridDecimal | None
    p_ref: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    p_end: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    ref_open_ms: ExchMs
    end_ms: ExchMs

    @model_validator(mode="after")
    def _together(self) -> Self:
        given = [self.outcome, self.log_return, self.p_ref, self.p_end]
        if any(item is None for item in given) and any(item is not None for item in given):
            raise ValueError("outcome, log_return, p_ref and p_end come together")
        return self


class BarrierPart(RecordModel):
    """The barrier label's facts (``brain_targets.BarrierLabel``)."""

    outcome: BarrierOutcome | None
    scored_as: BarrierOutcome | None
    ambiguous: StrictBool
    fill_open_ms: ExchMs | None
    fill_price: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    exit_open_ms: ExchMs | None
    r_multiple: GridDecimal | None
    mfe_r: GridDecimal | None
    mae_r: GridDecimal | None

    @model_validator(mode="after")
    def _together(self) -> Self:
        if (self.outcome is None) != (self.scored_as is None):
            raise ValueError("outcome and scored_as come together")
        if self.ambiguous != (self.outcome is BarrierOutcome.AMBIGUOUS):
            raise ValueError("ambiguous is true exactly for an AMBIGUOUS outcome")
        if self.outcome is BarrierOutcome.AMBIGUOUS and self.scored_as is not (
            BarrierOutcome.STOP_FIRST
        ):
            raise ValueError("an AMBIGUOUS outcome is scored as STOP_FIRST")
        return self


class OutcomeLabelRecord(BrainRecord):
    """The final label of a prediction or a decision at one horizon (never PENDING)."""

    kind: Literal[RecordKind.OUTCOME_LABEL] = RecordKind.OUTCOME_LABEL
    label_id: LabelId
    subject_id: StrictStr
    horizon_s: HorizonS
    target_version: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    label_kind: LabelKind
    status: LabelStatus
    void_reason: VoidReason | None
    ready_ms: ExchMs
    direction: DirectionPart | None
    barrier: BarrierPart | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if _SUBJECT.fullmatch(self.subject_id) is None:
            raise ValueError("subject_id is a prd_ or dec_ id")
        if self.label_id != label_id_of(self.subject_id, self.horizon_s, self.target_version):
            raise ValueError("label_id is not the id of its subject, horizon and target version")
        if self.status is LabelStatus.PENDING:
            raise ValueError("a PENDING label is never recorded (labels are never partial)")
        if (self.status is LabelStatus.VOID) != (self.void_reason is not None):
            raise ValueError("a VOID label, and only it, names its reason")
        direction = self.label_kind is LabelKind.DIRECTION
        if direction != (self.direction is not None) or direction == (self.barrier is not None):
            raise ValueError("a label carries the part of its kind and only it")
        part = self.direction if self.direction is not None else self.barrier
        decided = part is not None and part.outcome is not None
        if decided != (self.status is LabelStatus.RESOLVED):
            raise ValueError("a RESOLVED label, and only it, has an outcome")
        return self

    @classmethod
    def of_direction(
        cls, label: DirectionLabel, *, subject_id: str, horizon_s: int, at_utc_ns: int
    ) -> Self:
        """The record of a final direction label of target version 1."""
        part = DirectionPart(
            outcome=label.outcome,
            log_return=label.log_return,
            p_ref=label.p_ref,
            p_end=label.p_end,
            ref_open_ms=label.ref_open_ms,
            end_ms=label.end_ms,
        )
        return cls(
            at_utc_ns=at_utc_ns,
            label_id=label_id_of(subject_id, horizon_s, TARGET_VERSION),
            subject_id=subject_id,
            horizon_s=horizon_s,
            target_version=TARGET_VERSION,
            label_kind=LabelKind.DIRECTION,
            status=label.status,
            void_reason=label.void_reason,
            ready_ms=label.ready_ms,
            direction=part,
            barrier=None,
        )

    @classmethod
    def of_barrier(
        cls, label: BarrierLabel, *, subject_id: str, horizon_s: int, at_utc_ns: int
    ) -> Self:
        """The record of a final barrier label of target version 1 (``horizon_s``: max hold)."""
        part = BarrierPart(
            outcome=label.outcome,
            scored_as=label.scored_as,
            ambiguous=label.ambiguous,
            fill_open_ms=label.fill_open_ms,
            fill_price=label.fill_price,
            exit_open_ms=label.exit_open_ms,
            r_multiple=label.r_multiple,
            mfe_r=label.mfe_r,
            mae_r=label.mae_r,
        )
        return cls(
            at_utc_ns=at_utc_ns,
            label_id=label_id_of(subject_id, horizon_s, TARGET_VERSION),
            subject_id=subject_id,
            horizon_s=horizon_s,
            target_version=TARGET_VERSION,
            label_kind=LabelKind.BARRIER,
            status=label.status,
            void_reason=label.void_reason,
            ready_ms=label.ready_ms,
            direction=None,
            barrier=part,
        )


# --- scores, weights and calibration ------------------------------------------------------------


class ScoreRecord(BrainRecord):
    """A cell's score snapshot (``brain_scoring.CellScore``) and its hash."""

    kind: Literal[RecordKind.SCORE] = RecordKind.SCORE
    score: CellScore
    score_sha256: Sha256Hex

    @model_validator(mode="after")
    def _hashed(self) -> Self:
        if self.score.sha256() != self.score_sha256:
            raise ValueError("score_sha256 is not the hash of the score")
        return self


class WeightSnapshotRecord(BrainRecord):
    """A pool's weight snapshot (``brain_weights.WeightSnapshot``) and its hash."""

    kind: Literal[RecordKind.WEIGHT_SNAPSHOT] = RecordKind.WEIGHT_SNAPSHOT
    snapshot: WeightSnapshot
    snapshot_sha256: Sha256Hex

    @model_validator(mode="after")
    def _hashed(self) -> Self:
        if self.snapshot.sha256() != self.snapshot_sha256:
            raise ValueError("snapshot_sha256 is not the hash of the snapshot")
        return self


class CalibrationSnapshotRecord(BrainRecord):
    """Every cell's calibration map (``brain_calibration.CalibrationSnapshot``) and its hash."""

    kind: Literal[RecordKind.CALIBRATION_SNAPSHOT] = RecordKind.CALIBRATION_SNAPSHOT
    snapshot: CalibrationSnapshot
    snapshot_sha256: Sha256Hex

    @model_validator(mode="after")
    def _hashed(self) -> Self:
        if self.snapshot.sha256() != self.snapshot_sha256:
            raise ValueError("snapshot_sha256 is not the hash of the snapshot")
        return self


# --- providers, the user's acts and security ----------------------------------------------------


class ProviderStateRecord(BrainRecord):
    """One TRANSITION of a provider's (or account's) state; never one record per failure."""

    kind: Literal[RecordKind.PROVIDER_STATE] = RecordKind.PROVIDER_STATE
    provider_id: ProviderId
    account_id: AccountId | None
    previous: ProviderBookState | None
    state: ProviderBookState
    until_utc_ns: UtcNs | None
    disabled_reason: DisabledReason | None
    cause: BrainReason | None
    consecutive_faults: Count

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.previous is self.state:
            raise ValueError("a record is a transition: the state changes")
        if (self.state is ProviderBookState.DISABLED) != (self.disabled_reason is not None):
            raise ValueError("a DISABLED state, and only it, names its reason")
        timed = {ProviderBookState.QUOTA, ProviderBookState.ERROR}
        if self.until_utc_ns is not None and self.state not in timed:
            raise ValueError("only QUOTA and ERROR last until a time")
        if self.state is ProviderBookState.ERROR and self.until_utc_ns is None:
            raise ValueError("an ERROR has a cooldown")
        return self


class BrainAdminRecord(BrainRecord):
    """One write of the user through a ``brain.*`` verb, journaled BEFORE it takes effect (C5).

    A sign-in code is never recorded: ``code_chars`` is its length only.
    """

    kind: Literal[RecordKind.BRAIN_ADMIN] = RecordKind.BRAIN_ADMIN
    verb: AdminVerb
    actor: Literal["HUMAN"]
    device_id: DeviceId
    provider_id: ProviderId | None
    account_id: AccountId | None
    before_sha256: Sha256Hex
    after_sha256: Sha256Hex
    terms_status: TermsStatus | None
    switch_reason: SwitchReason | None
    code_chars: Annotated[StrictInt, Field(ge=CODE_MIN_CHARS, le=CODE_MAX_CHARS)] | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.verb is AdminVerb.SIGNIN_CODE) != (self.code_chars is not None):
            raise ValueError("brain.signin.code, and only it, records the code's length")
        if (self.verb is AdminVerb.ACCOUNT_ACTIVATE) != (self.switch_reason is not None):
            raise ValueError("brain.account.activate, and only it, names the switch reason")
        if self.verb is AdminVerb.PROVIDER_ENABLE and (
            self.terms_status is None or self.provider_id is None
        ):
            raise ValueError("brain.provider.enable records the provider and the terms shown")
        return self


class SecurityEventRecord(BrainRecord):
    """A security event: what happened, who it concerns, never a value of the event."""

    kind: Literal[RecordKind.SECURITY_EVENT] = RecordKind.SECURITY_EVENT
    event: SecurityEventKind
    provider_id: ProviderId | None
    peer_uid: Annotated[StrictInt, Field(ge=0, le=MAX_UID)] | None
    request_id: RequestId | None
    detail_code: WireCode | None


# --- the journal's own records ------------------------------------------------------------------


class DayAnchorRecord(BrainRecord):
    """The first record of a daily file: the last hash and record count of the day before."""

    kind: Literal[RecordKind.DAY_ANCHOR] = RecordKind.DAY_ANCHOR
    utc_day: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    """Days since 1970-01-01 (UTC)."""
    previous_last_hash: Sha256Hex
    previous_records: Count


class KindCount(RecordModel):
    """How many records of one kind a checkpoint covers."""

    kind: RecordKind
    count: Count


class CheckpointRecord(BrainRecord):
    """The daily checkpoint: the records of the day by kind, and the hash of the derived tables."""

    kind: Literal[RecordKind.CHECKPOINT] = RecordKind.CHECKPOINT
    utc_day: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    records: Count
    kind_counts: tuple[KindCount, ...]
    state_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique([item.kind.value for item in self.kind_counts], "kind_counts")
        if sum(item.count for item in self.kind_counts) != self.records:
            raise ValueError("the counts by kind sum to records")
        return self


RECORD_MODELS: Final[Mapping[RecordKind, type[BrainRecord]]] = MappingProxyType(
    {
        RecordKind.CYCLE_STARTED: CycleStartedRecord,
        RecordKind.CYCLE_SKIPPED: CycleSkippedRecord,
        RecordKind.CYCLE_ABORTED: CycleAbortedRecord,
        RecordKind.AI_CALL: AiCallRecord,
        RecordKind.POOL: PoolRecord,
        RecordKind.CANDIDATE: CandidateRecord,
        RecordKind.DECISION: DecisionRecord,
        RecordKind.PREDICTION: PredictionRecord,
        RecordKind.OUTCOME_LABEL: OutcomeLabelRecord,
        RecordKind.SCORE: ScoreRecord,
        RecordKind.WEIGHT_SNAPSHOT: WeightSnapshotRecord,
        RecordKind.CALIBRATION_SNAPSHOT: CalibrationSnapshotRecord,
        RecordKind.PROVIDER_STATE: ProviderStateRecord,
        RecordKind.BRAIN_ADMIN: BrainAdminRecord,
        RecordKind.SECURITY_EVENT: SecurityEventRecord,
        RecordKind.DAY_ANCHOR: DayAnchorRecord,
        RecordKind.CHECKPOINT: CheckpointRecord,
        RecordKind.CALL_ATTEMPT: CallAttemptRecord,
    }
)
"""The model of every record kind; a kind without a model is a test failure."""


# --- the chain ----------------------------------------------------------------------------------


class ChainFault(StrEnum):
    """Why a journal line or link was refused."""

    TOO_LARGE = "TOO_LARGE"
    NOT_JSON = "NOT_JSON"
    BAD_ENTRY = "BAD_ENTRY"
    UNKNOWN_KIND = "UNKNOWN_KIND"
    BAD_RECORD = "BAD_RECORD"
    NOT_CANONICAL = "NOT_CANONICAL"
    HASH_MISMATCH = "HASH_MISMATCH"
    LINK_BROKEN = "LINK_BROKEN"


class ChainError(ValueError):
    """A journal line or link was refused at ``position`` (0 is the first line)."""

    def __init__(self, position: int, fault: ChainFault, detail: str) -> None:
        super().__init__(f"line {position}: {fault.value}: {detail}")
        self.position = position
        self.fault = fault


def chain(prev_hash: str, record: BrainRecord) -> str:
    """The ``record_hash`` of ``record`` after ``prev_hash``: the SHA-256 of the canonical JSON of
    ``{"prev_hash": prev_hash, "record": record}``.

    Raises:
        ValueError: ``prev_hash`` is not 64 lower-case hex characters.
        TypeError: ``record`` is not a ``BrainRecord``.
    """
    if not isinstance(record, BrainRecord):
        raise TypeError("record must be a BrainRecord")
    given: object = prev_hash
    if not isinstance(given, str) or _SHA256.fullmatch(given) is None:
        raise ValueError("prev_hash is 64 lower-case hex characters")
    return canonical_sha256({"prev_hash": prev_hash, "record": record.body()})


@dataclass(frozen=True, slots=True)
class JournalEntry:
    """One line of the journal: the hash before it, the record, and its own hash."""

    prev_hash: str
    record: BrainRecord
    record_hash: str

    @classmethod
    def seal(cls, prev_hash: str, record: BrainRecord) -> Self:
        """The entry of ``record`` after ``prev_hash``, its hash computed (``chain``)."""
        return cls(prev_hash, record, chain(prev_hash, record))

    def line(self) -> bytes:
        """The canonical JSON bytes of the entry (one journal line, without its newline)."""
        return canonical_bytes(
            {
                "prev_hash": self.prev_hash,
                "record": self.record.body(),
                "record_hash": self.record_hash,
            }
        )


def _record_of(tree: object, position: int) -> BrainRecord:
    if not isinstance(tree, dict):
        raise ChainError(position, ChainFault.BAD_RECORD, "the record is not an object")
    kind = tree.get("kind")
    model = next((RECORD_MODELS[item] for item in RecordKind if item.value == kind), None)
    if model is None:
        raise ChainError(position, ChainFault.UNKNOWN_KIND, "not a record kind")
    try:
        return model.model_validate_json(canonical_bytes(tree))
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "record"
        raise ChainError(position, ChainFault.BAD_RECORD, f"{where}: {first['type']}") from None


def read_entry(line: bytes, *, position: int = 0) -> JournalEntry:
    """The entry of one journal line, checked against its own hash.

    Raises:
        ChainError: the line is too large, not strict JSON, not an entry, holds a record its
            model refuses, is not the canonical spelling of its entry, or its hash does not match.
    """
    if len(line) > MAX_LINE_BYTES:
        raise ChainError(position, ChainFault.TOO_LARGE, f"{len(line)} bytes > {MAX_LINE_BYTES}")
    try:
        tree = loads_strict(line)
    except CanonicalJsonError as exc:
        raise ChainError(position, ChainFault.NOT_JSON, str(exc)) from None
    if not isinstance(tree, dict) or set(tree) != _ENTRY_KEYS:
        raise ChainError(
            position, ChainFault.BAD_ENTRY, "keys are not prev_hash, record, record_hash"
        )
    prev_hash, record_hash = tree["prev_hash"], tree["record_hash"]
    if not isinstance(prev_hash, str) or not isinstance(record_hash, str):
        raise ChainError(position, ChainFault.BAD_ENTRY, "the hashes are text")
    record = _record_of(tree["record"], position)
    written = JournalEntry(prev_hash, record, record_hash)
    if written.line() != line:
        raise ChainError(position, ChainFault.NOT_CANONICAL, "not the canonical line of its record")
    try:
        computed = chain(prev_hash, record)
    except ValueError:
        raise ChainError(position, ChainFault.BAD_ENTRY, "prev_hash is not a SHA-256") from None
    if record_hash != computed:
        raise ChainError(position, ChainFault.HASH_MISMATCH, "record_hash does not match")
    return written


def verify_chain(lines: Sequence[bytes], *, start: str = GENESIS_HASH) -> tuple[JournalEntry, ...]:
    """Every entry of ``lines``, each checked against its hash and linked to the one before.

    Raises:
        ChainError: the first line that breaks the chain, by position.
    """
    entries: list[JournalEntry] = []
    expected = start
    for position, line in enumerate(lines):
        entry = read_entry(line, position=position)
        if entry.prev_hash != expected:
            raise ChainError(
                position, ChainFault.LINK_BROKEN, "prev_hash is not the hash before it"
            )
        entries.append(entry)
        expected = entry.record_hash
    return tuple(entries)


# --- call attempts in a journal (task B7 replay) ------------------------------------------------


class AttemptState(StrEnum):
    """What a journal says about one request id once every record of it is read."""

    REFUSED_BEFORE_BEGIN = "REFUSED_BEFORE_BEGIN"
    """A LOCAL_REFUSAL at ADMISSION and no BEGIN: never handed off."""
    OPEN_MAYBE_SENT = "OPEN_MAYBE_SENT"
    """A BEGIN that nothing closed (a crash or a shutdown after it): unresolved and MAYBE SENT."""
    REFUSED_NOT_SENT = "REFUSED_NOT_SENT"
    """A BEGIN closed by a LOCAL_REFUSAL before the handoff."""
    REFUSED_MAYBE_SENT = "REFUSED_MAYBE_SENT"
    """A BEGIN closed by a LOCAL_REFUSAL after the handoff was attempted."""
    RESULT = "RESULT"
    """A BEGIN closed by the real AI_CALL of its result."""


NOT_SENT_STATES: Final = frozenset(
    {AttemptState.REFUSED_BEFORE_BEGIN, AttemptState.REFUSED_NOT_SENT}
)
"""The only states in which the journal proves the request never reached the link; every other
state counts as sent or maybe sent."""
_BEGUN_STATES: Final = frozenset(AttemptState) - {AttemptState.REFUSED_BEFORE_BEGIN}
"""The states of a request id that has a BEGIN, and so the binding of it."""


class AttemptFault(StrEnum):
    """Why a record cannot follow the records of its request id before it."""

    BEGIN_AFTER_USE = "BEGIN_AFTER_USE"
    """A BEGIN for a request id the journal already used (a second BEGIN included)."""
    ADMISSION_AFTER_USE = "ADMISSION_AFTER_USE"
    """An ADMISSION refusal of a used request id that is not DUPLICATE_REQUEST."""
    DUPLICATE_WITHOUT_USE = "DUPLICATE_WITHOUT_USE"
    """A DUPLICATE_REQUEST refusal of a request id that neither the records before it nor the
    statuses carried in name: the use it refers to is not in the journal."""
    REFUSAL_WITHOUT_BEGIN = "REFUSAL_WITHOUT_BEGIN"
    """A refusal of a stage after BEGIN, with no BEGIN of its request id."""
    RESULT_WITHOUT_BEGIN = "RESULT_WITHOUT_BEGIN"
    """An AI_CALL with no BEGIN of its request id: every call core owns is begun before it is
    handed off, and no AI_CALL line was written before CALL_ATTEMPT existed."""
    ALREADY_CLOSED = "ALREADY_CLOSED"
    """A result or a refusal of an attempt that is already closed: a late or a second answer
    never reopens it."""
    BINDING_MISMATCH = "BINDING_MISMATCH"
    """A LOCAL_REFUSAL whose binding is not the binding of its BEGIN."""
    RESULT_MISMATCH = "RESULT_MISMATCH"
    """An AI_CALL that is not the result of its BEGIN (``AttemptBinding.mismatches``)."""


class AttemptError(ValueError):
    """A record broke the life of its attempt at ``position`` (0 is the first record)."""

    def __init__(self, position: int, fault: AttemptFault) -> None:
        super().__init__(f"record {position}: {fault.value}")
        self.position = position
        self.fault = fault


@dataclass(frozen=True, slots=True)
class AttemptStatus:
    """The state of one request id, the positions of its records in the records read, and the
    binding of its BEGIN (None when it has none)."""

    request_id: str
    state: AttemptState
    positions: tuple[int, ...]
    binding: AttemptBinding | None

    def __post_init__(self) -> None:
        held: tuple[object, object, object, object] = (
            self.request_id,
            self.state,
            self.positions,
            self.binding,
        )
        if (
            type(held[0]) is not str
            or type(held[1]) is not AttemptState
            or type(held[2]) is not tuple
            or not all(type(item) is int for item in self.positions)
            or (held[3] is not None and type(held[3]) is not AttemptBinding)
        ):
            raise TypeError("a status is a request id, a state, int positions and a binding")
        if (self.state in _BEGUN_STATES) != (self.binding is not None):
            raise ValueError("a status holds the binding of its BEGIN, and only a begun one does")
        if self.binding is not None and self.binding.request_id != self.request_id:
            raise ValueError("the binding is the binding of the status's request id")


def _after_admission(
    state: AttemptState | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if record.reason is AttemptReason.DUPLICATE_REQUEST:
        return AttemptFault.DUPLICATE_WITHOUT_USE if state is None else state
    if state is None:
        return AttemptState.REFUSED_BEFORE_BEGIN
    return AttemptFault.ADMISSION_AFTER_USE


def _after_refusal(
    state: AttemptState | None, begun: AttemptBinding | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:
        return AttemptFault.REFUSAL_WITHOUT_BEGIN
    if state is not AttemptState.OPEN_MAYBE_SENT:
        return AttemptFault.ALREADY_CLOSED
    if record.binding != begun:
        return AttemptFault.BINDING_MISMATCH
    # The stage decides the handoff (the model holds the stored one to it); none is maybe sent.
    if record.stage is None or HANDOFF_OF_STAGE[record.stage] is Handoff.ATTEMPTED:
        return AttemptState.REFUSED_MAYBE_SENT
    return AttemptState.REFUSED_NOT_SENT


def _after_attempt(
    state: AttemptState | None, begun: AttemptBinding | None, record: CallAttemptRecord
) -> AttemptState | AttemptFault:
    if record.event is AttemptEvent.BEGIN:
        return AttemptState.OPEN_MAYBE_SENT if state is None else AttemptFault.BEGIN_AFTER_USE
    if record.stage is AttemptStage.ADMISSION:
        return _after_admission(state, record)
    return _after_refusal(state, begun, record)


def _after_result(
    state: AttemptState | None, begun: AttemptBinding | None, record: AiCallRecord
) -> AttemptState | AttemptFault:
    if state is None or state is AttemptState.REFUSED_BEFORE_BEGIN:
        return AttemptFault.RESULT_WITHOUT_BEGIN
    if state is not AttemptState.OPEN_MAYBE_SENT:
        return AttemptFault.ALREADY_CLOSED
    if begun is None or begun.mismatches(record):
        return AttemptFault.RESULT_MISMATCH
    return AttemptState.RESULT


def attempt_states(
    records: Sequence[BrainRecord], *, start: Sequence[AttemptStatus] = ()
) -> tuple[AttemptStatus, ...]:
    """The state of every request id that ``start`` carries in or that a CALL_ATTEMPT or an
    AI_CALL of ``records`` names: those of ``start`` first, in its order, then the others in the
    order of their first record; records of other kinds are passed over.

    ``records`` is the journal from genesis (``start`` empty) or a window of it, and ``start`` is
    then what ``attempt_states`` gave for every record before the window, as ``verify_chain``
    takes the hash before it: a call that spans two daily files replays across them. A status's
    ``positions`` are positions in ``records``; one carried in keeps none of its earlier ones.

    A BEGIN opens an attempt; the real AI_CALL of its result or one LOCAL_REFUSAL after BEGIN
    closes it; nothing reopens it. A BEGIN left open is OPEN_MAYBE_SENT: a crash or a shutdown
    after BEGIN never reads as "not sent". Records are judged in journal order; ``at_utc_ns`` is
    the writer's clock reading and orders nothing here.

    Raises:
        TypeError: an item of ``records`` is not a ``BrainRecord``, or of ``start`` not an
            ``AttemptStatus``.
        ValueError: ``start`` names a request id twice.
        AttemptError: the first record that breaks the life of its attempt, by position.
    """
    states: dict[str, AttemptState] = {}
    begins: dict[str, AttemptBinding] = {}
    positions: dict[str, list[int]] = {}
    for carried in start:
        status: object = carried
        if type(status) is not AttemptStatus:
            raise TypeError("start holds AttemptStatus values")
        if carried.request_id in states:
            raise ValueError("start names each request id once")
        states[carried.request_id] = carried.state
        positions[carried.request_id] = []
        if carried.binding is not None:
            begins[carried.request_id] = carried.binding
    for position, record in enumerate(records):
        given: object = record
        if not isinstance(given, BrainRecord):
            raise TypeError("records are BrainRecords")
        step: AttemptState | AttemptFault
        if isinstance(record, CallAttemptRecord):
            request = record.binding.request_id
            step = _after_attempt(states.get(request), begins.get(request), record)
            if record.event is AttemptEvent.BEGIN and isinstance(step, AttemptState):
                begins[request] = record.binding
        elif isinstance(record, AiCallRecord):
            request = record.request_id
            step = _after_result(states.get(request), begins.get(request), record)
        else:
            continue
        if isinstance(step, AttemptFault):
            raise AttemptError(position, step)
        states[request] = step
        positions.setdefault(request, []).append(position)
    return tuple(
        AttemptStatus(request, states[request], tuple(where), begins.get(request))
        for request, where in positions.items()
    )
