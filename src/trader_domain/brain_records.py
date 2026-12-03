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

Owner document: the brain plan of 2026-10-15, task B4 (``brain_records``), C4 (the hash-chained
    journal, ingested by Phase 5's first migration keyed by ``record_hash``), C5 (BRAIN_ADMIN
    before the effect), section 5.3 (the ``brain.*`` verbs), section 6 (determinism, fail
    closed), tasks B7 (provider book, admin, journal), B8 (cycle, predictions, labels, scores) and
    B9 (discussion); the Phase 4 plan, task R2 (``prev_hash`` and ``record_hash`` chains);
    GLOSSARY.md 0.5 (decimal text) and 2.13 (ids).
Filled in: the early brain (brain plan task B4, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self, cast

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
    ValidationInfo,
    field_validator,
    model_validator,
)

from trader_domain.brain_arming_scope import ArmingBookSelection, ArmingCallScope
from trader_domain.brain_baseline_state import (
    BaselineLabelEvidenceV1,
    BaselinePolicyV1,
    BaselineScoreV1,
    DirectionLabelPayloadV1,
    DirectionTargetPayloadV1,
)
from trader_domain.brain_baselines import (
    BaselineForecastV1,
    BaselineId,
    BaselineUnavailable,
    MomentumFitV1,
)
from trader_domain.brain_calibration import CalibrationSnapshot
from trader_domain.brain_catalog import (
    API_KEY_PROVIDERS,
    PLANS_OF,
    UID_OF,
    ProviderId,
    Role,
    TermsStatus,
    VendorPlan,
)
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ensemble import (
    Candidate,
    DecisionSource,
    DiscussionOutcome,
    Diversity,
    EnsemblePolicy,
    NoDecisionReason,
    OutcomeKind,
    PoolResult,
    RoleRouting,
    Skip,
    SkipReason,
    grid_value,
    pool_edge,
)
from trader_domain.brain_final_label_state import FinalLabelEvidenceV1, FinalLabelTargetV1
from trader_domain.brain_ids import (
    MAX_INT64,
    SHA256_PATTERN,
    AccountId,
    CurrentStatusOperationData,
    CycleId,
    DecisionId,
    EpisodeId,
    LabelId,
    ManagementPackRef,
    ManagementReviewId,
    ModelId,
    PackRef,
    PredictionId,
    RequestId,
    Sha256Hex,
    current_status_operation_id_of,
    cycle_id_of,
    decision_id_of,
    episode_id_of,
    final_label_id_of,
    label_id_of,
    management_request_id_of,
    pack_ref_of,
    prediction_id_of,
    request_id_of,
)
from trader_domain.brain_invocation import (
    CALL_EXPORT_MAX_LIFETIME_NS,
    InvocationKind,
    InvocationPublication,
    OriginalCallWindowV1,
    call_export_bytes,
    publication_data,
)
from trader_domain.brain_management import (
    ManagementScopeV1,
    check_management_scope,
    management_pack_from_bytes,
)
from trader_domain.brain_outputs import (
    AbstainReason,
    DecisionAction,
    ForecastPlan,
    ForecastStatus,
    GroundingPolicy,
    ObjectionLevel,
    PlanSide,
    RegimeView,
    SchemaMode,
    Stance,
    SymbolForecast,
    Triplet,
)
from trader_domain.brain_pack import (
    MAX_PACK_BYTES,
    MAX_PACK_SYMBOLS,
    STAT_QUANTUM,
    EvidencePack,
    MessageText,
    OutcomeClass,
    PackSymbol,
    pack_bytes,
)
from trader_domain.brain_scoring import CellScore
from trader_domain.brain_specs import SPECS
from trader_domain.brain_targets import (
    TARGET_HISTORY_HOURS,
    TARGET_VERSION,
    BarrierLabel,
    BarrierOutcome,
    DirectionLabel,
    LabelStatus,
    VoidReason,
)
from trader_domain.brain_weights import (
    WeightPolicy,
    WeightSnapshot,
)
from trader_domain.brain_wire import (
    AccountOperationRequestV1,
    AccountOperationResultV1,
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    Count,
    InvocationMetadataV1,
    InvocationMetadataV2,
    NativeCallCompletionV1,
    SchemaId,
    UtcNs,
    WireCode,
    WorkCallRequestV2,
    WorkCallResultV2,
    request_sha256,
)
from trader_domain.brain_work import (
    DispatchBindingV2,
    DispatchId,
    WorkGraphV1,
    WorkId,
    validate_dispatch_binding,
    work_graph_sha256,
)
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    canonical_sha256,
    loads_strict,
)
from trader_domain.clock import (
    NS_PER_MS,
    ClockBracketRead,
    ClockOffsetState,
    OffsetEstimate,
    OffsetObservation,
    OffsetReason,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_verdict import AiRiskView, RiskVerdict
from trader_domain.venues import VenueId

TERMINAL_RECORD_VERSION: Final = 2
CHARTER_INVOCATION_RECORD_VERSION: Final = 3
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
    EPISODE_OPENED = "EPISODE_OPENED"
    AI_CALL_PLANNED = "AI_CALL_PLANNED"
    ARMING_OPERATION = "ARMING_OPERATION"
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
    AI_DISPATCH = "AI_DISPATCH"
    CYCLE_FINISHED = "CYCLE_FINISHED"
    AI_INVOCATION = "AI_INVOCATION"
    ACCOUNT_OPERATION = "ACCOUNT_OPERATION"
    CANARY_VERDICT = "CANARY_VERDICT"
    INSTALLATION_OBSERVATION = "INSTALLATION_OBSERVATION"
    VERSION_STATUS_CONSUMPTION = "VERSION_STATUS_CONSUMPTION"
    MANAGEMENT_REVIEW = "MANAGEMENT_REVIEW"
    DAILY_SNAPSHOT_PLANNED = "DAILY_SNAPSHOT_PLANNED"
    BASELINE_COHORT = "BASELINE_COHORT"
    BASELINE_OUTCOME = "BASELINE_OUTCOME"
    BASELINE_MODEL = "BASELINE_MODEL"
    BASELINE_SCORE = "BASELINE_SCORE"
    WORK_DECLARED = "WORK_DECLARED"
    RISK_REF = "RISK_REF"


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


class JournalRecord(RecordModel):
    """Strict common record data; an exact native kind/model is still required by the owner.

    This base has no wire version default. Concrete legacy BrainRecord remains
    Literal1; explicit version2 records use this version-neutral base.
    Capability is a reader compatibility fact, never authentication or rollback approval.
    """

    kind: RecordKind
    at_utc_ns: UtcNs
    v: StrictInt

    def body(self) -> dict[str, object]:
        """The record as canonical-JSON-ready data (what the chain hashes)."""
        return self.model_dump(mode="python")


class BrainRecord(JournalRecord):
    """The unchanged version1 envelope of all18 accepted legacy concrete kinds."""

    v: Literal[1] = RECORD_VERSION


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


class CycleStartedRecordV2(JournalRecord):
    """Version2 original pool policy; release readers need exact revision3.

    Weight/calibration contents are already durable snapshot records. Selection
    uses only this START's immutable journal prefix, never later RAM/settings.
    Historical v1 cycles have no recoverable horizon policy and stay HOLD.
    """

    kind: Literal[RecordKind.CYCLE_STARTED] = RecordKind.CYCLE_STARTED
    v: Literal[2] = 2
    cycle_id: CycleId
    boundary_exch_ms: ExchMs
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    symbols: Annotated[tuple[PackSymbol, ...], Field(min_length=1, max_length=MAX_PACK_SYMBOLS)]
    providers: Annotated[tuple[ProviderId, ...], Field(min_length=1)]
    horizons_s: Annotated[tuple[StrictInt, ...], Field(min_length=1, max_length=2)]
    pool_min_ok: Annotated[StrictInt, Field(ge=1, le=9)]

    @field_validator("v", mode="before")
    @classmethod
    def _native_v2(cls, value: object) -> object:
        if type(value) is not int or value != TERMINAL_RECORD_VERSION:
            raise ValueError("cycle policy requires native version2")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # Reuse v1's native scope/member/pack validators without changing them.
        CycleStartedRecord.model_validate(
            {name: getattr(self, name) for name in CycleStartedRecord.model_fields if name != "v"},
            strict=True,
        )
        if tuple(sorted(set(self.horizons_s))) != self.horizons_s or any(
            h not in (3600, 14400) for h in self.horizons_s
        ):
            raise ValueError("pool horizons are a sorted unique subset of native forecast v1")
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


class CycleFinishState(StrEnum):
    COMPLETE = "COMPLETE"
    INCOMPLETE = "INCOMPLETE"


class CycleRequestState(StrEnum):
    RESULT_RECORDED = "RESULT_RECORDED"
    LOCAL_REFUSAL = "LOCAL_REFUSAL"
    DELIVERY_UNKNOWN = "DELIVERY_UNKNOWN"


class CycleRequestFinish(RecordModel):
    """Actual Core outcome metadata; LOCAL_REFUSAL is never a vendor ABSTAIN."""

    provider_id: ProviderId
    request_id: RequestId
    attempt: AttemptNo
    state: CycleRequestState
    result_record_hash: Sha256Hex | None
    reason_code: ReasonCode | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.provider_id in API_KEY_PROVIDERS:
            raise ValueError("a reserved API adapter cannot forecast")
        if (self.state is CycleRequestState.RESULT_RECORDED) != (
            self.result_record_hash is not None
        ):
            raise ValueError("only an actual result names its durable record hash")
        if self.state is not CycleRequestState.RESULT_RECORDED and self.reason_code is None:
            raise ValueError("a missing result has an explicit Core reason")
        return self


class CycleFinishedRecord(JournalRecord):
    """Version2 terminal orchestration metadata, not provider/risk/readiness authority.

    INCOMPLETE preserves uncertainty; it never claims a delivery, forecast or
    reconciliation. The producer/replay owner verifies referenced START/AI_CALL/
    PREDICTION rows against the actual journal before publishing derived state.
    Older version1 readers reject UNKNOWN_KIND; rollback needs release-owner
    capability support. No old concrete record is upgraded to version2.
    """

    kind: Literal[RecordKind.CYCLE_FINISHED] = RecordKind.CYCLE_FINISHED
    v: Literal[2] = 2
    cycle_id: CycleId
    started_record_hash: Sha256Hex
    pack_sha256: Sha256Hex
    state: CycleFinishState
    requests: Annotated[tuple[CycleRequestFinish, ...], Field(max_length=18)]
    prediction_ids: Annotated[tuple[PredictionId, ...], Field(max_length=72)]

    @field_validator("v", mode="before")
    @classmethod
    def _native_v2(cls, value: object) -> object:
        if type(value) is not int or value != TERMINAL_RECORD_VERSION:
            raise ValueError("terminal record requires native version2")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique([row.request_id for row in self.requests], "terminal requests")
        _sorted_unique(self.prediction_ids, "terminal prediction ids")
        if self.state is CycleFinishState.COMPLETE and (
            not self.requests
            or any(row.state is CycleRequestState.DELIVERY_UNKNOWN for row in self.requests)
        ):
            raise ValueError("complete requires known request outcomes")
        first_attempts = {row.provider_id for row in self.requests if row.attempt == 0}
        for row in self.requests:
            if row.attempt and row.provider_id not in first_attempts:
                raise ValueError("a repair cannot omit its original attempt")
            if row.request_id != request_id_of(
                self.cycle_id, Role.FORECASTER, row.provider_id, row.attempt
            ):
                raise ValueError("terminal request is not this cycle/provider/attempt")
        return self


# --- calls --------------------------------------------------------------------------------------


class AiDispatchRecord(BrainRecord):
    """Core fsyncs this debit BEFORE sending a v1 request; no prompt/credential bytes.

    A dispatch may have executed when delivery is uncertain. Replay never refunds
    it or fabricates a completed answer. v1 AI_CALL records and wire stay exact;
    worker req2 cannot be represented by this record and must be refused.
    """

    kind: Literal[RecordKind.AI_DISPATCH] = RecordKind.AI_DISPATCH
    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    role: Role
    purpose: CallPurpose
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex | None
    pack_ref: PackRef | None
    prompt_sha256: Sha256Hex
    charter_sha256: Sha256Hex | None
    context_ref: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
    context_generation: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    context_sha256: Sha256Hex
    deadline_utc_ns: UtcNs

    arming: ArmingCallScope | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _dispatch_scope_rules(self)
        if self.deadline_utc_ns < self.at_utc_ns:
            raise ValueError("dispatch deadline elapsed")
        return self


def _arming_record_scope(record: "AiDispatchRecord | AiDispatchRecordV3 | AiCallRecord") -> None:
    if (
        record.purpose is not CallPurpose.DECISION
        or record.episode_id is not None
        or record.symbol is not None
        or record.round_no != 0
        or (record.role, record.output_schema_id)
        not in ((Role.RISK, "brain.advisor.v1"), (Role.FINAL, "arming.v1"))
    ):
        raise ValueError("closed ARMING record scope differs")
    scope = record.arming
    if scope is None:
        raise ValueError("closed ARMING record scope required")
    if (record.role is Role.FINAL) != (scope.risk_call_record_hash is not None):
        raise ValueError("ARMING FINAL requires its actual RISK record")


def _dispatch_scope_rules(self: "AiDispatchRecord | AiDispatchRecordV3") -> None:
    if self.arming is not None:
        _arming_record_scope(self)
    if self.output_schema_id == "review.v2":
        raise ValueError("management dispatch requires its version2 codec")
    in_episode = self.role in _DISCUSSION_ROLES and self.arming is None
    if in_episode != (self.episode_id is not None) or in_episode != (self.symbol is not None):
        raise ValueError("dispatch episode scope differs")
    if (
        self.episode_id is not None
        and self.symbol is not None
        and self.episode_id != episode_id_of(self.cycle_id, self.symbol)
    ):
        raise ValueError("dispatch episode differs")
    if (self.round_no != 0) != in_episode:
        raise ValueError("dispatch round differs")
    scope = self.cycle_id if self.episode_id is None else self.episode_id
    if self.request_id != request_id_of(
        scope, self.role, self.provider_id, self.attempt, round_no=self.round_no
    ):
        raise ValueError("dispatch v1 request differs")
    decision = self.purpose is CallPurpose.DECISION
    if decision != (self.pack_sha256 is not None) or decision != (self.charter_sha256 is not None):
        raise ValueError("decision needs pack and actual charter binding")
    if (self.pack_sha256 is None) != (self.pack_ref is None) or (
        self.pack_sha256 is not None and self.pack_ref != pack_ref_of(self.pack_sha256)
    ):
        raise ValueError("dispatch pack differs")


class AiInvocationRecord(JournalRecord):
    """P6 invocation context fsynced after its unchanged budget debit, before send.

    New kind/version2 leaves every historical record's bytes and meaning intact.
    Only metadata/digests are persisted; prompts and schema bytes stay on wire.
    The producer verifies the referenced native debit and lifecycle entries.
    """

    kind: Literal[RecordKind.AI_INVOCATION] = RecordKind.AI_INVOCATION
    v: Literal[2] = TERMINAL_RECORD_VERSION
    request_id: RequestId
    context: InvocationMetadataV1

    @field_validator("v", mode="before")
    @classmethod
    def _native_v2(cls, value: object) -> object:
        if type(value) is not int or value != TERMINAL_RECORD_VERSION:
            raise ValueError("native invocation record version2 required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if type(self.v) is not int or self.at_utc_ns != self.context.issued_utc_ns:
            raise ValueError("invocation record envelope differs")
        return self


class AiInvocationRecordV3(JournalRecord):
    """Original debit-bound expected charter, fsynced before native delivery."""

    kind: Literal[RecordKind.AI_INVOCATION] = RecordKind.AI_INVOCATION
    v: Literal[3] = 3
    request_id: RequestId
    context: InvocationMetadataV2
    call_payload_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    coordinator_call_window: OriginalCallWindowV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("v", mode="before")
    @classmethod
    def _native_v3(cls, value: object) -> object:
        if type(value) is not int or value != CHARTER_INVOCATION_RECORD_VERSION:
            raise ValueError("native invocation record version3 required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if type(self.v) is not int or self.at_utc_ns != self.context.issued_utc_ns:
            raise ValueError("invocation record envelope differs")
        if self.context.work_declared_record_hash is not None:
            raise ValueError("WORK context requires invocation record4")
        if (self.coordinator_call_window is None) != (
            self.context.coordinator_declared_record_hash is None
        ):
            raise ValueError("coordinator context needs its original persisted call window")
        if self.coordinator_call_window is not None and (
            self.coordinator_call_window.expires_mono_ns
            - self.coordinator_call_window.issued_mono_ns
            > CALL_EXPORT_MAX_LIFETIME_NS
        ):
            raise ValueError("coordinator call window exceeds the existing export lifetime")
        if self.call_payload_sha256 is not None and (
            self.context.scope_record_hash is None
            or self.context.probe_only
            or self.context.coordinator_declared_record_hash is not None
        ):
            raise ValueError("original payload locator needs its ordinary or MANAGEMENT scope")
        return self


type NativeAiInvocation = AiInvocationRecord | AiInvocationRecordV3 | AiInvocationRecordV4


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

    arming: ArmingCallScope | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.output_schema_id == "review.v2":
            raise ValueError("management result requires its version2 codec")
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
        if self.arming is not None:
            _arming_record_scope(self)
        in_episode = self.role in _DISCUSSION_ROLES and self.arming is None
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


class ManagementReviewRecord(JournalRecord):
    """The original durable MANAGEMENT request scope, never a completed result.

    The canonical pack is retained for result replay after a Core restart. Prompt
    bytes remain outside the journal; their complete request digest is bound here.
    """

    kind: Literal[RecordKind.MANAGEMENT_REVIEW] = RecordKind.MANAGEMENT_REVIEW
    v: Literal[1] = 1
    request_id: RequestId
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    attempt: AttemptNo
    scope: ManagementScopeV1
    pack_document: Annotated[StrictStr, Field(max_length=96 * 1024)]
    request_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if type(self.v) is not int:
            raise ValueError("native management request version required")
        try:
            pack = management_pack_from_bytes(self.pack_document.encode("ascii"))
        except (ValueError, UnicodeError):
            raise ValueError("canonical management request pack required") from None
        check_management_scope(self.scope, pack)
        if (
            self.request_id
            != management_request_id_of(self.scope.review_id, self.provider_id, self.attempt)
            or not self.at_utc_ns < self.scope.deadline_utc_ns
        ):
            raise ValueError("management original request binding differs")
        return self


def _management_call_scope(  # noqa: PLR0913 -- Bind each original native identity field explicitly.
    scope: ManagementScopeV1,
    *,
    request_id: str,
    provider: ProviderId,
    attempt: int,
    review_id: str,
    episode_id: str,
    pack_ref: str,
    pack_sha256: str,
    deadline_utc_ns: int,
) -> None:
    if (
        review_id != scope.review_id
        or episode_id != scope.episode_id
        or request_id != management_request_id_of(review_id, provider, attempt)
        or pack_ref != scope.pack_ref
        or pack_sha256 != scope.pack_sha256
        or deadline_utc_ns != scope.deadline_utc_ns
    ):
        raise ValueError("management call and original scope differ")


class AiDispatchRecordV2(JournalRecord):
    """Explicit MANAGEMENT debit on the existing provider budget ledger."""

    kind: Literal[RecordKind.AI_DISPATCH] = RecordKind.AI_DISPATCH
    v: Literal[2] = 2
    request_id: RequestId
    cycle_id: ManagementReviewId
    episode_id: EpisodeId
    symbol: None
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    role: Literal[Role.FINAL]
    purpose: Literal[CallPurpose.DECISION]
    round_no: Literal[0]
    attempt: AttemptNo
    output_schema_id: Literal["review.v2"]
    pack_sha256: Sha256Hex
    pack_ref: ManagementPackRef
    prompt_sha256: Sha256Hex
    charter_sha256: Sha256Hex
    context_ref: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
    context_generation: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    context_sha256: Sha256Hex
    deadline_utc_ns: UtcNs
    scope_kind: Literal["MANAGEMENT"]
    scope: ManagementScopeV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if type(self.v) is not int or type(self.round_no) is not int:
            raise ValueError("native management version/round required")
        _management_call_scope(
            self.scope,
            request_id=self.request_id,
            provider=self.provider_id,
            attempt=self.attempt,
            review_id=self.cycle_id,
            episode_id=self.episode_id,
            pack_ref=self.pack_ref,
            pack_sha256=self.pack_sha256,
            deadline_utc_ns=self.deadline_utc_ns,
        )
        if self.deadline_utc_ns < self.at_utc_ns:
            raise ValueError("management dispatch deadline elapsed")
        return self


class ManagementCompletionReceiptV1(RecordModel):
    """Actual Core receive bracket and original successful export, including late facts.

    These public DATA fields are not independently an authentication or timeliness
    grant. Consumers bind them to the physical original request/debit/invocation.
    """

    v: Literal[1] = 1
    publication: InvocationPublication
    received: ClockBracketRead
    boot_id: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]
    time_namespace: Annotated[
        StrictStr, Field(pattern=r"^(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)$")
    ]
    native_result_sha256: Sha256Hex

    @field_validator("v", mode="before")
    @classmethod
    def _native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native completion receipt version1 required")
        return value

    @field_validator("publication", mode="before")
    @classmethod
    def _publication(cls, value: object) -> InvocationPublication:
        return publication_data(value)

    @field_validator("received", mode="before")
    @classmethod
    def _bracket(cls, value: object) -> ClockBracketRead:
        original = value if isinstance(value, ClockBracketRead) else None
        data = (
            {
                "monotonic_before_ns": original.monotonic_before_ns,
                "host_utc_ns": original.host_utc_ns,
                "monotonic_after_ns": original.monotonic_after_ns,
            }
            if original is not None
            else value
        )
        if (
            type(data) is not dict
            or set(data) != {"monotonic_before_ns", "host_utc_ns", "monotonic_after_ns"}
            or any(type(item) is not int or not 0 <= item <= MAX_INT64 for item in data.values())
        ):
            raise ValueError("actual ordered Core receipt bracket required")
        before, utc, after = (
            data[key] for key in ("monotonic_before_ns", "host_utc_ns", "monotonic_after_ns")
        )
        if before > after:
            raise ValueError("actual ordered Core receipt bracket required")
        return (
            original
            if original is not None
            else ClockBracketRead(
                monotonic_before_ns=before, host_utc_ns=utc, monotonic_after_ns=after
            )
        )


def management_completion_time_reason(
    receipt: ManagementCompletionReceiptV1,
) -> BrainReason | None:
    """Classify the captured original native window; never read processing time."""
    publication, bracket = receipt.publication, receipt.received
    if (receipt.boot_id, receipt.time_namespace) != (
        publication.boot_id,
        publication.time_namespace,
    ) or bracket.monotonic_before_ns < publication.issued_mono_ns:
        return BrainReason.STALE_RESPONSE
    if bracket.monotonic_after_ns >= publication.expires_mono_ns:
        return BrainReason.LATE
    return None


class AiCallRecordV2(JournalRecord):
    """Durable checked MANAGEMENT result; no entry or execution authority."""

    kind: Literal[RecordKind.AI_CALL] = RecordKind.AI_CALL
    v: Literal[2] = 2
    request_id: RequestId
    cycle_id: ManagementReviewId
    episode_id: EpisodeId
    symbol: None
    role: Literal[Role.FINAL]
    purpose: Literal[CallPurpose.DECISION]
    round_no: Literal[0]
    attempt: AttemptNo
    output_schema_id: Literal["review.v2"]
    pack_sha256: Sha256Hex
    pack_ref: ManagementPackRef
    prompt_sha256: Sha256Hex
    deadline_utc_ns: UtcNs
    result: BrainCallResult
    check: CheckStatus
    check_reason: BrainReason | None
    check_message: MessageText | None
    scope_kind: Literal["MANAGEMENT"]
    scope: ManagementScopeV1
    completion_receipt: ManagementCompletionReceiptV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if type(self.v) is not int or type(self.round_no) is not int:
            raise ValueError("native management version/round required")
        if self.result.request_id != self.request_id:
            raise ValueError("management result belongs to another request")
        _management_call_scope(
            self.scope,
            request_id=self.request_id,
            provider=self.result.provider_id,
            attempt=self.attempt,
            review_id=self.cycle_id,
            episode_id=self.episode_id,
            pack_ref=self.pack_ref,
            pack_sha256=self.pack_sha256,
            deadline_utc_ns=self.deadline_utc_ns,
        )
        answered = self.result.outcome is CallOutcome.OK
        if (self.check is CheckStatus.NOT_CHECKED) == answered:
            raise ValueError("management answers require an actual semantic check")
        if self.check is CheckStatus.ABSTAIN:
            if self.check_reason is None:
                raise ValueError("management check refusal needs its reason")
        elif self.check_reason is not None or self.check_message is not None:
            raise ValueError("only management check refusal has a reason/message")
        if self.completion_receipt is not None:
            if self.completion_receipt.native_result_sha256 != canonical_sha256(
                self.result.model_dump(mode="python")
            ):
                raise ValueError("completion receipt belongs to another native result")
            if (
                self.check is CheckStatus.PARSED
                and management_completion_time_reason(self.completion_receipt) is not None
            ):
                raise ValueError("unproven completion cannot carry a parsed answer")
        return self


type NativeAiDispatch = (
    AiDispatchRecord | AiDispatchRecordV2 | AiDispatchRecordV3 | AiDispatchRecordV4
)
type NativeAiCall = AiCallRecord | AiCallRecordV2 | AiCallRecordV3 | AiCallRecordV4 | AiCallRecordV5


# --- the pool, the gate and the decision ----------------------------------------------------------


class CanaryVerdict(StrEnum):
    """The original native completion branch, never persistent call permission."""

    ACCEPTED_CURRENT = "ACCEPTED_CURRENT"
    REJECTED = "REJECTED"


class CanaryVerdictRecordV1(JournalRecord):
    """A native canary disposition joined to its original debit and completed call.

    Missing history is unknown. Replaying this fact restores neither readiness
    nor STATUS, and generation0 acceptance never grants DECISION permission.
    """

    kind: Literal[RecordKind.CANARY_VERDICT] = RecordKind.CANARY_VERDICT
    v: Literal[1] = 1
    request_id: RequestId
    dispatch_record_hash: Sha256Hex
    call_record_hash: Sha256Hex
    verdict: CanaryVerdict

    @field_validator("v", mode="before")
    @classmethod
    def _native_v1(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native canary verdict version1 required")
        return value


@dataclass(frozen=True, slots=True, repr=False)
class InstallationSourceData:
    """Closed historical public source facts; never native admission authority."""

    stable_sha256: str
    cli_version: str
    boot_id: str
    time_namespace: str


_INSTALLATION_SOURCE_MAX_BYTES: Final = 65536
_INSTALLATION_ROW_MAX_BYTES: Final = 4096
_INSTALLATION_PROJECTION_FIELDS: Final = frozenset(
    {
        "format",
        "boot_id",
        "time_namespace",
        "published_mono_ns",
        "observation_max_age_ms",
        "release",
        "observations",
    }
)
_INSTALLATION_RELEASE_FIELDS: Final = frozenset(
    {
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
    }
)
_INSTALLATION_OBSERVATION_FIELDS: Final = frozenset(
    {
        "format",
        "provider_id",
        "runner_uid",
        "cli_uid",
        "sv",
        "seq",
        "bundle_sha256",
        "table_sha256",
        "receipt_sha256",
        "tree_pin_sha256",
        "tree_sha256",
        "cli_version",
        "stdout_sha256",
        "stderr_sha256",
        "measured_mono_ns",
    }
)


def _installation_object(value: object, fields: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != fields:
        raise ValueError("closed public installation object required")
    return cast("dict[str, object]", value)


def _installation_text(value: object, pattern: str) -> str:
    if type(value) is not str or re.fullmatch(pattern, value) is None:
        raise ValueError("closed installation native text required")
    return value


def _installation_int(value: object, *, positive: bool = False) -> int:
    if type(value) is not int or not int(positive) <= value <= MAX_INT64:
        raise ValueError("closed installation native integer required")
    return value


def _installation_release(value: object) -> dict[str, object]:
    release = _installation_object(value, _INSTALLATION_RELEASE_FIELDS)
    _installation_text(release["sv"], r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
    _installation_int(release["seq"], positive=True)
    for name in _INSTALLATION_RELEASE_FIELDS - {"sv", "seq"}:
        _installation_text(release[name], SHA256_PATTERN)
    return release


def _installation_row(value: object, release: dict[str, object]) -> dict[str, object]:
    row = _installation_object(value, _INSTALLATION_OBSERVATION_FIELDS)
    if len(canonical_bytes(row)) > _INSTALLATION_ROW_MAX_BYTES:
        raise ValueError("bounded historical observation required")
    provider_text = _installation_text(row["provider_id"], r"[a-z][a-z0-9_]*")
    provider = ProviderId(provider_text)
    if (
        provider not in SPECS
        or row["format"] != "brain.startup.v1"
        or _installation_int(row["runner_uid"]) != UID_OF[provider] + 30
        or _installation_int(row["cli_uid"]) != UID_OF[provider]
        or any(type(row[k]) is not type(v) or row[k] != v for k, v in release.items())
    ):
        raise ValueError("installation provider/release relation required")
    _installation_text(row["cli_version"], r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
    for name in ("tree_pin_sha256", "tree_sha256", "stdout_sha256", "stderr_sha256"):
        _installation_text(row[name], SHA256_PATTERN)
    _installation_int(row["measured_mono_ns"])
    if row["tree_pin_sha256"] != row["tree_sha256"]:
        raise ValueError("installation measured tree differs")
    return row


def installation_source_data(source_json: str, provider: ProviderId) -> InstallationSourceData:
    """Validate historical public structure; never current Clock or compiled approval."""
    if type(source_json) is not str or type(provider) is not ProviderId:
        raise ValueError("native historical source DATA required")
    data = source_json.encode("utf-8")
    if not 0 < len(data) <= _INSTALLATION_SOURCE_MAX_BYTES:
        raise ValueError("bounded installation source required")
    value = _installation_object(loads_strict(data), _INSTALLATION_PROJECTION_FIELDS)
    if canonical_bytes(value) + b"\n" != data or value["format"] != "brain.installation.v1":
        raise ValueError("closed canonical installation source required")
    boot = _installation_text(value["boot_id"], r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
    domain = _installation_text(
        value["time_namespace"], r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)"
    )
    published = _installation_int(value["published_mono_ns"])
    age_ms = _installation_int(value["observation_max_age_ms"], positive=True)
    release = _installation_release(value["release"])
    rows = value["observations"]
    if type(rows) is not list or not 0 < len(rows) <= len(SPECS):
        raise ValueError("installation observations required")
    observed = [_installation_row(row, release) for row in rows]
    names = [cast("str", row["provider_id"]) for row in observed]
    if names != sorted(set(names)):
        raise ValueError("sorted unique installation observations required")
    if any(
        not 0 <= published - cast("int", row["measured_mono_ns"]) <= age_ms * 1000000
        for row in observed
    ):
        raise ValueError("historical observation publication relation differs")
    selected = [row for row in observed if row["provider_id"] == provider.value]
    if len(selected) != 1:
        raise ValueError("one installation provider required")
    row = selected[0]
    return InstallationSourceData(
        canonical_sha256(
            {
                "format": "brain.current-status-installation/v1",
                "release": release,
                "provider_id": provider.value,
                "runner_uid": row["runner_uid"],
                "cli_version": row["cli_version"],
                "tree_sha256": row["tree_sha256"],
            }
        ),
        cast("str", row["cli_version"]),
        boot,
        domain,
    )


class InstallationObservationRecordV1(JournalRecord):
    """Native owner fact, recorded only after genuine held commit or clean retirement."""

    kind: Literal[RecordKind.INSTALLATION_OBSERVATION] = RecordKind.INSTALLATION_OBSERVATION
    v: Literal[1] = 1
    provider_id: ProviderId
    stage: Literal["ACCEPTED", "RETIRED"]
    source_json: StrictStr | None = Field(repr=False)
    source_sha256: Sha256Hex | None
    previous_accepted_record_hash: Sha256Hex | None
    accepted_record_hash: Sha256Hex | None

    @field_validator("v", mode="before")
    @classmethod
    def _native_v1(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native installation observation version1 required")
        return value

    @model_validator(mode="after")
    def _relation(self) -> Self:
        if self.stage == "ACCEPTED":
            if self.source_json is None or self.accepted_record_hash is not None:
                raise ValueError("accepted exact source required")
            if sha256(self.source_json.encode("utf-8")).hexdigest() != self.source_sha256:
                raise ValueError("installation source hash differs")
            installation_source_data(self.source_json, self.provider_id)
        elif (
            self.source_json is not None
            or self.source_sha256 is not None
            or self.previous_accepted_record_hash is not None
            or self.accepted_record_hash is None
        ):
            raise ValueError("retired exact accepted reference required")
        return self


@dataclass(frozen=True, slots=True, repr=False)
class VersionTransitionData:
    """Three earlier same-prefix witnesses; constructing DATA grants nothing."""

    provider_id: ProviderId
    previous_installation_sha256: str
    stable_installation_sha256: str
    old_accepted_record_hash: str
    old_retired_record_hash: str
    new_accepted_record_hash: str

    def event_id(self) -> str:
        if type(self) is not VersionTransitionData or type(self.provider_id) is not ProviderId:
            raise ValueError("native version transition DATA required")
        fields = {
            "format": "brain.current-status-version-event/v1",
            "provider_id": self.provider_id.value,
        }
        for name in (
            "previous_installation_sha256",
            "stable_installation_sha256",
            "old_accepted_record_hash",
            "old_retired_record_hash",
            "new_accepted_record_hash",
        ):
            value = getattr(self, name)
            if type(value) is not str or _SHA256.fullmatch(value) is None:
                raise ValueError("native version transition hash required")
            fields[name] = value
        return canonical_sha256(fields)


class VersionStatusConsumptionRecordV1(JournalRecord):
    """Permanent reserved/possibly unknown event; no refund, readiness or success."""

    kind: Literal[RecordKind.VERSION_STATUS_CONSUMPTION] = RecordKind.VERSION_STATUS_CONSUMPTION
    v: Literal[1] = 1
    provider_id: ProviderId
    source_event_id: Sha256Hex
    previous_installation_sha256: Sha256Hex
    stable_installation_sha256: Sha256Hex
    old_accepted_record_hash: Sha256Hex
    old_retired_record_hash: Sha256Hex
    new_accepted_record_hash: Sha256Hex
    purpose: Literal["VERIFIED_VERSION"]
    account_id: AccountId
    account_add_record_hash: Sha256Hex
    activation_record_hash: Sha256Hex
    context_generation: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    start_nonce: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{32}$")]
    boot_id: StrictStr
    time_namespace: StrictStr
    operation_id: Sha256Hex
    context_ref: StrictStr
    context_sha256: Sha256Hex
    observed_installation_sha256: Sha256Hex
    issued_mono_ns: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    expires_mono_ns: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]

    @field_validator("v", mode="before")
    @classmethod
    def _native_v1(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("native version consumption version1 required")
        return value

    @model_validator(mode="after")
    def _relation(self) -> Self:
        operation = CurrentStatusOperationData(
            purpose=self.purpose,
            provider=self.provider_id,
            account_id=self.account_id,
            account_add_record_hash=self.account_add_record_hash,
            activation_record_hash=self.activation_record_hash,
            context_generation=self.context_generation,
            start_nonce=self.start_nonce,
            boot_id=self.boot_id,
            time_namespace=self.time_namespace,
            stable_installation_sha256=self.stable_installation_sha256,
        )
        if current_status_operation_id_of(operation) != self.operation_id:
            raise ValueError("current operation hash differs")
        transition = VersionTransitionData(
            self.provider_id,
            self.previous_installation_sha256,
            self.stable_installation_sha256,
            self.old_accepted_record_hash,
            self.old_retired_record_hash,
            self.new_accepted_record_hash,
        )
        if self.source_event_id != transition.event_id():
            raise ValueError("original version event hash differs")
        if (
            self.context_ref != f"status/{self.provider_id.value}.json"
            or not self.issued_mono_ns < self.expires_mono_ns
            or self.expires_mono_ns - self.issued_mono_ns > 300000 * 1000000
        ):
            raise ValueError("current context reference/window differs")
        document = {
            "format": "brain.account-current-status-context.v1",
            "purpose": self.purpose,
            "provider_id": self.provider_id.value,
            "runner_uid": UID_OF[self.provider_id] + 30,
            "account_id": self.account_id,
            "account_add_record_hash": self.account_add_record_hash,
            "activation_record_hash": self.activation_record_hash,
            "context_generation": self.context_generation,
            "start_nonce": self.start_nonce,
            "boot_id": self.boot_id,
            "time_namespace": self.time_namespace,
            "issued_mono_ns": self.issued_mono_ns,
            "expires_mono_ns": self.expires_mono_ns,
            "stable_installation_sha256": self.stable_installation_sha256,
            "observed_installation_sha256": self.observed_installation_sha256,
            "operation_id": self.operation_id,
        }
        if sha256(canonical_bytes(document) + b"\n").hexdigest() != self.context_sha256:
            raise ValueError("returned current context hash differs")
        return self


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


class DecisionRecordV2(JournalRecord):
    """Explicit non-LIVE order decision; legacy EARLY records remain predictions."""

    v: Literal[2] = 2
    kind: Literal[RecordKind.DECISION] = RecordKind.DECISION
    decision_id: DecisionId
    episode_id: EpisodeId
    cycle_id: CycleId
    book: Literal["PAPER", "SIMULATION"]
    outcome: OutcomeView
    outcome_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.episode_id != episode_id_of(self.cycle_id, self.outcome.symbol):
            raise ValueError("episode differs from cycle and symbol")
        if self.decision_id != decision_id_of(self.episode_id):
            raise ValueError("decision differs from episode")
        if canonical_sha256(self.outcome.model_dump(mode="python")) != self.outcome_sha256:
            raise ValueError("outcome digest differs")
        return self

    @classmethod
    def of(
        cls,
        outcome: DiscussionOutcome,
        *,
        cycle_id: str,
        at_utc_ns: int,
        book: Literal["PAPER", "SIMULATION"],
    ) -> Self:
        episode = episode_id_of(cycle_id, outcome.symbol)
        return cls(
            at_utc_ns=at_utc_ns,
            decision_id=decision_id_of(episode),
            episode_id=episode,
            cycle_id=cycle_id,
            book=book,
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


class BrainAdminRecordV2(JournalRecord):
    """Version2 BRAIN_ADMIN: brain.account.add with the account's vendor plan (brain plan B0, B7).

    The vendor plan of each account lives in the brain journal; provider.enable re-reads the
    register chip of that plan when it is enabled. Only brain.account.add is written at
    version2; every other verb, and every version1 add written before, stays version1
    (``BrainAdminRecord``), whose fields and rules this record shares unchanged.
    """

    kind: Literal[RecordKind.BRAIN_ADMIN] = RecordKind.BRAIN_ADMIN
    v: Literal[2] = 2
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
    plan: VendorPlan

    @field_validator("v", mode="before")
    @classmethod
    def _native_v2(cls, value: object) -> object:
        if type(value) is not int or value != TERMINAL_RECORD_VERSION:
            raise ValueError("an account plan requires native version2")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # Reuse version1's native rules without changing them.
        BrainAdminRecord.model_validate(
            {name: getattr(self, name) for name in BrainAdminRecord.model_fields if name != "v"},
            strict=True,
        )
        if self.verb is not AdminVerb.ACCOUNT_ADD:
            raise ValueError("only brain.account.add records a vendor plan")
        if (
            self.provider_id is None
            or self.account_id is None
            or self.plan not in PLANS_OF[self.provider_id]
        ):
            raise ValueError("the plan is one of the added account's provider plans")
        return self


class SecurityEventRecord(BrainRecord):
    """A security event: what happened, who it concerns, never a value of the event."""

    kind: Literal[RecordKind.SECURITY_EVENT] = RecordKind.SECURITY_EVENT
    event: SecurityEventKind
    provider_id: ProviderId | None
    peer_uid: Annotated[StrictInt, Field(ge=0, le=MAX_UID)] | None
    request_id: RequestId | DispatchId | None
    detail_code: WireCode | None


# --- the journal's own records ------------------------------------------------------------------


class DayAnchorRecord(BrainRecord):
    """The first record of a daily file: the last hash and record count of the day before."""

    kind: Literal[RecordKind.DAY_ANCHOR] = RecordKind.DAY_ANCHOR
    utc_day: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    """Days since 1970-01-01 (UTC)."""
    previous_last_hash: Sha256Hex
    previous_records: Count


LegacyRecordKind = Literal[
    RecordKind.CYCLE_STARTED,
    RecordKind.CYCLE_SKIPPED,
    RecordKind.CYCLE_ABORTED,
    RecordKind.AI_CALL,
    RecordKind.POOL,
    RecordKind.CANDIDATE,
    RecordKind.DECISION,
    RecordKind.PREDICTION,
    RecordKind.OUTCOME_LABEL,
    RecordKind.SCORE,
    RecordKind.WEIGHT_SNAPSHOT,
    RecordKind.CALIBRATION_SNAPSHOT,
    RecordKind.PROVIDER_STATE,
    RecordKind.BRAIN_ADMIN,
    RecordKind.SECURITY_EVENT,
    RecordKind.DAY_ANCHOR,
    RecordKind.CHECKPOINT,
    RecordKind.AI_DISPATCH,
]
"""The accepted18 members of checkpointv1, independent of later reader kinds."""


class KindCount(RecordModel):
    """Version1 checkpoint counts; the accepted legacy member set stays closed."""

    kind: LegacyRecordKind
    count: Count

    @field_validator("kind", mode="before")
    @classmethod
    def _native_kind(cls, value: object, info: ValidationInfo) -> object:
        # Keep version1's strict native Enum boundary. JSON has only strings;
        # its exact Literal18 validator still owns the accepted member set.
        if info.mode == "python" and type(value) is not RecordKind:
            raise ValueError("native version1 record kind required")
        return value


class JournalKindCount(RecordModel):
    """Version2 checkpoint counts including actual terminal records."""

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


class CheckpointRecordV2(JournalRecord):
    """An explicit version2 checkpoint after actual version2 history begins."""

    kind: Literal[RecordKind.CHECKPOINT] = RecordKind.CHECKPOINT
    v: Literal[2] = 2
    utc_day: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    records: Count
    kind_counts: tuple[JournalKindCount, ...]
    state_sha256: Sha256Hex

    @field_validator("v", mode="before")
    @classmethod
    def _native_v2(cls, value: object) -> object:
        if type(value) is not int or value != TERMINAL_RECORD_VERSION:
            raise ValueError("checkpoint requires native version2")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique([item.kind.value for item in self.kind_counts], "kind_counts")
        if sum(item.count for item in self.kind_counts) != self.records:
            raise ValueError("the counts by kind sum to records")
        return self


class AccountOperationRecordV1(BrainRecord):
    """Separate SYSTEM lifecycle, retaining actual HUMAN ancestor and request identity."""

    kind: Literal[RecordKind.ACCOUNT_OPERATION] = RecordKind.ACCOUNT_OPERATION
    stage: Literal["INTENT", "PUBLISHED", "DISPATCH_CLAIMED", "REVOKED", "TERMINAL", "UNKNOWN"]
    provider_id: ProviderId
    account_id: AccountId
    purpose: Literal["LOGOUT", "REMOVE"]
    request_id: Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
    operation_id: Sha256Hex
    admin_record_hash: Sha256Hex
    account_add_record_hash: Sha256Hex
    previous_operation_record_hash: Sha256Hex | None
    context_sha256: Sha256Hex | None
    budget_policy_sha256: Sha256Hex | None = None
    installation_sha256: Sha256Hex | None = None
    reason: Literal["CANCELLED", "DEADLINE", "SESSION_ENDED", "ACCOUNT_REVOKED"] | None = None
    context_retirement: Literal["UNCONFIRMED"] | None = None
    start_nonce: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{32}$")] | None
    request: AccountOperationRequestV1 | None
    result: AccountOperationResultV1 | None

    @model_validator(mode="after")
    def operation_stage(self) -> Self:  # noqa: C901, PLR0912 -- Complete closed stage and lineage rules in one validator.
        if self.stage == "INTENT":
            if (
                self.previous_operation_record_hash is not None
                or self.request is not None
                or self.result is not None
                or self.context_sha256 is not None
                or self.start_nonce is not None
                or self.budget_policy_sha256 is not None
                or self.installation_sha256 is not None
            ):
                raise ValueError("intent cannot claim later publication")
        else:
            if self.previous_operation_record_hash is None:
                raise ValueError("operation predecessor required")
            if self.stage in {"DISPATCH_CLAIMED", "TERMINAL"} and self.request is None:
                raise ValueError("published request required")
        if self.stage == "PUBLISHED" and (
            self.request is not None or self.context_sha256 is None or self.start_nonce is None
        ):
            raise ValueError("publication retains preceding context without selfhash cycle")
        if self.stage == "REVOKED":
            if self.reason is None or self.context_retirement != "UNCONFIRMED":
                raise ValueError(
                    "revocation records intent before native retirement acknowledgement"
                )
        elif self.reason is not None or self.context_retirement is not None:
            raise ValueError("retirement fields only at revocation")
        if (self.stage == "TERMINAL" and self.result is None) or (
            self.result is not None and self.stage not in {"TERMINAL", "UNKNOWN"}
        ):
            raise ValueError("result only at terminal or late UNKNOWN history")
        if self.request is not None:
            for name in (
                "provider_id",
                "account_id",
                "purpose",
                "request_id",
                "operation_id",
                "admin_record_hash",
            ):
                if getattr(self.request, name) != getattr(self, name):
                    raise ValueError("request lineage mismatch")
        if self.result is not None and self.request is not None:
            for name in AccountOperationRequestV1.model_fields:
                if name not in {
                    "action",
                    "account_operation_version",
                    "boot_id",
                    "time_namespace",
                    "issued_mono_ns",
                    "expires_mono_ns",
                } and getattr(self.request, name) != getattr(self.result, name):
                    raise ValueError("result lineage mismatch")
        return self


def _native_timing_version(value: object) -> object:
    if type(value) is not int:
        raise ValueError("timing record version is a native integer")
    return value


TimingVersion1 = Annotated[Literal[1], BeforeValidator(_native_timing_version)]

TimingVersion3 = Annotated[Literal[3], BeforeValidator(_native_timing_version)]

TimingUnavailableReason = Literal["SOURCE_UNAVAILABLE", "OFFSET_UNAVAILABLE"]


class ClockSampleV1(RecordModel):
    """Exact supplied sample DATA; no measurement, installation or source authority."""

    offset_ns: StrictInt
    rtt_ns: StrictInt
    uncertainty_ns: StrictInt
    anchor_utc_ns: StrictInt
    anchor_mono_ns: StrictInt
    server_time_ms: StrictInt

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        self.to_sample()
        return self

    @classmethod
    def from_sample(cls, sample: OffsetSample) -> Self:
        return cls(
            offset_ns=sample.offset_ns,
            rtt_ns=sample.rtt_ns,
            uncertainty_ns=sample.uncertainty_ns,
            anchor_utc_ns=sample.anchor_utc_ns,
            anchor_mono_ns=sample.anchor_mono_ns,
            server_time_ms=sample.server_time_ms,
        )

    def to_sample(self) -> OffsetSample:
        return OffsetSample(
            self.offset_ns,
            self.rtt_ns,
            self.uncertainty_ns,
            self.anchor_utc_ns,
            self.anchor_mono_ns,
            self.server_time_ms,
        )


class ClockEstimateV1(RecordModel):
    """The existing estimate fields, including unavailable values and original reasons."""

    state: ClockOffsetState
    reasons: tuple[OffsetReason, ...]
    offset_ns: StrictInt | None
    uncertainty_ns: Annotated[StrictInt, Field(ge=0)] | None
    rtt_ns: Annotated[StrictInt, Field(ge=0)] | None
    sample_age_ns: StrictInt | None
    samples_usable: Annotated[StrictInt, Field(ge=0)]
    samples_held: Annotated[StrictInt, Field(ge=0)]

    @classmethod
    def from_estimate(cls, estimate: OffsetEstimate) -> Self:
        return cls(
            state=estimate.state,
            reasons=estimate.reasons,
            offset_ns=estimate.offset_ns,
            uncertainty_ns=estimate.uncertainty_ns,
            rtt_ns=estimate.rtt_ns,
            sample_age_ns=estimate.sample_age_ns,
            samples_usable=estimate.samples_usable,
            samples_held=estimate.samples_held,
        )

    def to_estimate(self) -> OffsetEstimate:
        return OffsetEstimate(
            self.state,
            self.reasons,
            self.offset_ns,
            self.uncertainty_ns,
            self.rtt_ns,
            self.sample_age_ns,
            self.samples_usable,
            self.samples_held,
        )


class ExchangeObservationV1(RecordModel):
    """A detached copy of one actual owner capture, never simultaneous-read proof."""

    source: VenueId
    host_utc_ns: StrictInt
    monotonic_ns: StrictInt
    selected_sample: ClockSampleV1 | None
    estimate: ClockEstimateV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        self.to_owned()
        return self

    @classmethod
    def from_owned(cls, observed: OwnedExchangeObservation) -> Self:
        point = observed.point
        return cls(
            source=observed.source,
            host_utc_ns=point.host_utc_ns,
            monotonic_ns=point.monotonic_ns,
            selected_sample=None
            if point.selected_sample is None
            else ClockSampleV1.from_sample(point.selected_sample),
            estimate=ClockEstimateV1.from_estimate(point.estimate),
        )

    def to_owned(self) -> OwnedExchangeObservation:
        return OwnedExchangeObservation(
            self.source,
            OffsetObservation(
                self.host_utc_ns,
                self.monotonic_ns,
                None if self.selected_sample is None else self.selected_sample.to_sample(),
                self.estimate.to_estimate(),
            ),
        )


class ExchangeTimingV1(RecordModel):
    """One captured point's correction or explicit missing timing; no host fallback."""

    observation: ExchangeObservationV1 | None
    exchange_ms: ExchMs | None
    unavailable_reason: TimingUnavailableReason | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.observation is None:
            if self.exchange_ms is not None or self.unavailable_reason != "SOURCE_UNAVAILABLE":
                raise ValueError("missing observation needs explicit source unavailability")
            return self
        estimate = self.observation.estimate.to_estimate()
        if not estimate.usable_for_signing or estimate.offset_ns is None:
            if self.exchange_ms is not None or self.unavailable_reason != "OFFSET_UNAVAILABLE":
                raise ValueError("unavailable correction keeps its original observation")
            return self
        expected = (self.observation.host_utc_ns + estimate.offset_ns) // NS_PER_MS
        if self.exchange_ms != expected or self.unavailable_reason is not None:
            raise ValueError("exchange time differs from its captured correction")
        return self

    @classmethod
    def from_owned(cls, observed: OwnedExchangeObservation) -> Self:
        snapshot = ExchangeObservationV1.from_owned(observed)
        estimate = snapshot.estimate.to_estimate()
        if not estimate.usable_for_signing or estimate.offset_ns is None:
            return cls(
                observation=snapshot, exchange_ms=None, unavailable_reason="OFFSET_UNAVAILABLE"
            )
        return cls(
            observation=snapshot,
            exchange_ms=(snapshot.host_utc_ns + estimate.offset_ns) // NS_PER_MS,
            unavailable_reason=None,
        )

    @classmethod
    def unavailable(
        cls,
        reason: TimingUnavailableReason,
        *,
        observation: ExchangeObservationV1 | None = None,
    ) -> Self:
        return cls(observation=observation, exchange_ms=None, unavailable_reason=reason)


class OriginalDeadlineV1(RecordModel):
    """Producer-supplied original pair; this codec never projects or renews a deadline."""

    deadline_utc_ns: UtcNs
    deadline_exch_ms: ExchMs
    origin: ExchangeTimingV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.origin.exchange_ms is None:
            raise ValueError("an original deadline pair needs its actual known origin")
        return self


class CyclePolicySnapshotV1(RecordModel):
    """Original CyclePolicy DATA; bounds are the existing B8 policy bounds."""

    enabled: StrictBool
    symbols: Annotated[tuple[PackSymbol, ...], Field(min_length=1, max_length=MAX_PACK_SYMBOLS)]
    cycle_offset_s: Annotated[StrictInt, Field(ge=5, le=120)]
    forecast_deadline_s: Annotated[StrictInt, Field(ge=120, le=600)]
    horizons_s: Annotated[tuple[StrictInt, ...], Field(min_length=1)]
    max_repair: AttemptNo
    cadence_s: Annotated[StrictInt, Field(ge=300, le=86400)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if len(self.symbols) != len(set(self.symbols)):
            raise ValueError("cycle policy symbols are unique")
        if self.horizons_s != tuple(sorted(set(self.horizons_s))) or not set(self.horizons_s) <= {
            900,
            3600,
            14400,
        }:
            raise ValueError("cycle policy horizons differ from the existing B8 policy")
        return self


class EnsemblePolicySnapshotV1(RecordModel):
    min_ok: StrictInt
    min_edge: Decimal
    local_weight_cap: Decimal
    debate_max_per_day: StrictInt
    debate_dedupe_s: StrictInt
    debate_rounds: StrictInt
    forecast_deadline_s: StrictInt
    advisor_timeout_s: StrictInt
    final_timeout_s: StrictInt

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        self.to_policy()
        return self

    @classmethod
    def from_policy(cls, policy: EnsemblePolicy) -> Self:
        return cls(
            min_ok=policy.min_ok,
            min_edge=policy.min_edge,
            local_weight_cap=policy.local_weight_cap,
            debate_max_per_day=policy.debate_max_per_day,
            debate_dedupe_s=policy.debate_dedupe_s,
            debate_rounds=policy.debate_rounds,
            forecast_deadline_s=policy.forecast_deadline_s,
            advisor_timeout_s=policy.advisor_timeout_s,
            final_timeout_s=policy.final_timeout_s,
        )

    def to_policy(self) -> EnsemblePolicy:
        return EnsemblePolicy(
            self.min_ok,
            self.min_edge,
            self.local_weight_cap,
            self.debate_max_per_day,
            self.debate_dedupe_s,
            self.debate_rounds,
            self.forecast_deadline_s,
            self.advisor_timeout_s,
            self.final_timeout_s,
        )


class RoleChainV1(RecordModel):
    role: Role
    providers: tuple[ProviderId, ...]


class RoutingSnapshotV1(RecordModel):
    chains: tuple[RoleChainV1, ...]
    forecasters: tuple[ProviderId, ...] | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _sorted_unique([row.role.value for row in self.chains], "routing roles")
        if self.forecasters is not None:
            _sorted_unique([provider.value for provider in self.forecasters], "forecasters")
        self.to_routing()
        return self

    @classmethod
    def from_routing(cls, routing: RoleRouting) -> Self:
        return cls(
            chains=tuple(
                RoleChainV1(role=role, providers=providers)
                for role, providers in sorted(routing.chains.items(), key=lambda row: row[0].value)
            ),
            forecasters=None
            if routing.forecasters is None
            else tuple(sorted(routing.forecasters, key=lambda provider: provider.value)),
        )

    def to_routing(self) -> RoleRouting:
        return RoleRouting(
            {row.role: row.providers for row in self.chains},
            None if self.forecasters is None else frozenset(self.forecasters),
        )


def _existing_record_rules(record: JournalRecord, model: type[JournalRecord]) -> None:
    """Reuse accepted field rules without changing or emitting a legacy record."""
    fields = {name: getattr(record, name) for name in model.model_fields if name != "v"}
    fields["v"] = model.model_fields["v"].default
    model.model_validate(fields, strict=True)


class WeightPolicySnapshotV1(RecordModel):
    """Every input field of the existing immutable WeightPolicy, without defaults."""

    min_n_eff: StrictInt
    shrink_n0: StrictInt
    half_life_days: StrictInt
    step_cap: Decimal
    local_weight_cap: Decimal
    w_clim_initial: Decimal

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        self.to_policy()
        return self

    def to_policy(self) -> WeightPolicy:
        return WeightPolicy(
            min_n_eff=self.min_n_eff,
            shrink_n0=self.shrink_n0,
            half_life_days=self.half_life_days,
            step_cap=self.step_cap,
            local_weight_cap=self.local_weight_cap,
            w_clim_initial=self.w_clim_initial,
        )


class ScorePolicySnapshotV1(RecordModel):
    """The full ScorePolicy constructor input captured by a daily plan."""

    cadence_s: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    weights: WeightPolicySnapshotV1
    parent: Annotated[Decimal, Field(allow_inf_nan=False)]


class ExpectedWeightSnapshotV1(RecordModel):
    role: Role
    target_version: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    horizon_s: HorizonS
    snapshot_sha256: Sha256Hex


DAILY_UTC_DAY_NS: Final = 86_400_000_000_000

DAILY_DUE_UTC_NS: Final = 1_800_000_000_000


class DailySnapshotPlannedRecord(JournalRecord):
    """The immutable source prefix, policy and complete expected daily payload roster."""

    kind: Literal[RecordKind.DAILY_SNAPSHOT_PLANNED] = RecordKind.DAILY_SNAPSHOT_PLANNED
    v: Annotated[Literal[1], BeforeValidator(_native_timing_version)] = 1
    utc_day: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    observed: ExchangeTimingV1
    as_of_ms: ExchMs
    source_tip_hash: Sha256Hex
    policy: ScorePolicySnapshotV1
    expected_weights: tuple[ExpectedWeightSnapshotV1, ...]
    calibration_sha256: Sha256Hex | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        observation = self.observed.observation
        if (
            observation is None
            or self.observed.exchange_ms != self.as_of_ms
            or observation.host_utc_ns // DAILY_UTC_DAY_NS != self.utc_day
            or observation.host_utc_ns % DAILY_UTC_DAY_NS < DAILY_DUE_UTC_NS
        ):
            raise ValueError("daily plan needs its actual due UTC point and exchange correction")
        keys = tuple(
            (row.role.value, row.target_version, row.horizon_s) for row in self.expected_weights
        )
        if keys != tuple(sorted(set(keys))):
            raise ValueError("daily weight roster is sorted and has one hash per scope")
        if self.expected_weights and self.calibration_sha256 is None:
            raise ValueError("a daily weight batch requires its calibration hash")
        return self


class WeightSnapshotRecordV2(JournalRecord):
    kind: Literal[RecordKind.WEIGHT_SNAPSHOT] = RecordKind.WEIGHT_SNAPSHOT
    v: Annotated[Literal[2], BeforeValidator(_native_timing_version)] = 2
    snapshot: WeightSnapshot
    snapshot_sha256: Sha256Hex
    daily_plan_record_hash: Sha256Hex
    published: ExchangeTimingV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, WeightSnapshotRecord)
        return self


class CalibrationSnapshotRecordV2(JournalRecord):
    kind: Literal[RecordKind.CALIBRATION_SNAPSHOT] = RecordKind.CALIBRATION_SNAPSHOT
    v: Annotated[Literal[2], BeforeValidator(_native_timing_version)] = 2
    snapshot: CalibrationSnapshot
    snapshot_sha256: Sha256Hex
    daily_plan_record_hash: Sha256Hex
    published: ExchangeTimingV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, CalibrationSnapshotRecord)
        return self


class OutcomeLabelRecordV2(JournalRecord):
    """Original ordinary label evidence and actual observed publication; no effect authority."""

    kind: Literal[RecordKind.OUTCOME_LABEL] = RecordKind.OUTCOME_LABEL
    v: Annotated[Literal[2], BeforeValidator(_native_timing_version)] = 2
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
    prediction_record_hash: Sha256Hex
    evidence: BaselineLabelEvidenceV1
    available: ExchangeTimingV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, OutcomeLabelRecord)
        point = self.available.observation
        direction = self.direction
        if (
            self.label_kind is not LabelKind.DIRECTION
            or not self.subject_id.startswith("prd_")
            or direction is None
            or point is None
            or self.available.exchange_ms is None
            or self.available.exchange_ms < self.ready_ms
            or self.evidence.completion_mono_ns > point.monotonic_ns
            or (
                self.evidence.schedule_observed_mono_ns is not None
                and self.evidence.schedule_observed_mono_ns > point.monotonic_ns
            )
            or self.evidence.page.end_ms != direction.end_ms - 1
            or self.evidence.page.requested_limit != self.horizon_s // 60
            or direction.end_ms - direction.ref_open_ms != self.horizon_s * 1000
        ):
            raise ValueError("ordinary label lacks its original range and observed publication")
        return self


class OutcomeLabelRecordV3(JournalRecord):
    """Actual FINAL event truth; always hypothetical and distinct from trade PnL."""

    kind: Literal[RecordKind.OUTCOME_LABEL] = RecordKind.OUTCOME_LABEL
    v: TimingVersion3 = 3
    label_id: LabelId
    subject_id: DecisionId
    horizon_s: HorizonS
    target_version: Literal[1] = 1
    label_kind: LabelKind
    interpretation: Literal["HYPOTHETICAL"] = "HYPOTHETICAL"
    status: LabelStatus
    void_reason: VoidReason | None
    ready_ms: ExchMs
    direction: DirectionPart | None
    barrier: BarrierPart | None
    decision_record_hash: Sha256Hex
    episode_opened_record_hash: Sha256Hex
    final_call_record_hash: Sha256Hex
    pack_sha256: Sha256Hex
    target: FinalLabelTargetV1
    target_sha256: Sha256Hex
    evidence: FinalLabelEvidenceV1
    available: ExchangeTimingV1

    @model_validator(mode="after")
    def _final_event(self) -> Self:
        if self.label_id != final_label_id_of(
            self.subject_id, self.label_kind.value, self.horizon_s, self.target_version
        ):
            raise ValueError("FINAL label event identity differs")
        if (self.label_kind.value, self.horizon_s) != (
            self.target.label_kind,
            self.target.horizon_s,
        ) or self.target_sha256 != self.target.sha256():
            raise ValueError("FINAL original target differs")
        direction = self.label_kind is LabelKind.DIRECTION
        if direction != (self.direction is not None) or direction == (self.barrier is not None):
            raise ValueError("FINAL label carries exactly its declared part")
        part = self.direction if self.direction is not None else self.barrier
        if (
            self.status is LabelStatus.PENDING
            or (self.status is LabelStatus.VOID) != (self.void_reason is not None)
            or (self.status is LabelStatus.RESOLVED)
            != (part is not None and part.outcome is not None)
        ):
            raise ValueError("FINAL outcomes retain final status and missing facts")
        if self.direction is not None and (self.direction.ref_open_ms, self.direction.end_ms) != (
            self.target.start_ms,
            self.target.end_ms,
        ):
            raise ValueError("FINAL direction reference differs")
        if self.ready_ms != self.target.end_ms + self.target.policy.embargo_s * 1000:
            raise ValueError("FINAL ready time differs from its original target policy")
        point = self.available.observation
        if (
            point is None
            or self.available.exchange_ms is None
            or self.available.exchange_ms < self.ready_ms
            or any(at > point.monotonic_ns for at in self.evidence.completion_mono_ns)
            or (
                self.evidence.schedule_observed_mono_ns is not None
                and self.evidence.schedule_observed_mono_ns > point.monotonic_ns
            )
        ):
            raise ValueError("FINAL label lacks actual observed availability")
        cursor = self.target.start_ms
        for page in self.evidence.pages:
            if page.end_ms + 1 - page.requested_limit * 60000 != cursor:
                raise ValueError("FINAL source pages differ from the declared original window")
            cursor = page.end_ms + 1
        if cursor != self.target.end_ms:
            raise ValueError("FINAL source window is incomplete")
        return self


type NativeOutcomeLabel = OutcomeLabelRecord | OutcomeLabelRecordV2 | OutcomeLabelRecordV3


class FinalDecisionOrigin(RecordModel):
    """An actual durable HUMAN PAPER selection at the original cycle start."""

    book: Literal[RiskBook.PAPER] = RiskBook.PAPER
    settings_generation: Annotated[StrictInt, Field(gt=0, le=MAX_INT64)]
    settings_record_hash: Sha256Hex
    settings_sha256: Sha256Hex

    @field_validator("settings_record_hash")
    @classmethod
    def persisted_settings(cls, value: str) -> str:
        if value == GENESIS_HASH:
            raise ValueError("PAPER requires a persisted HUMAN settings record")
        return value


type OriginalEnsembleMode = Literal["SINGLE", "MULTI", "DISCUSSION"]


class OriginalSingleScopeV1(RecordModel):
    """One retained forecast and decision seat scope from the original cycle selection."""

    provider_id: ProviderId
    account_id: AccountId
    activation_sha256: Sha256Hex
    context_generation: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    forecast_model_id: ModelId
    role_models: tuple[tuple[Role, ModelId], ...]

    @model_validator(mode="after")
    def _roles(self) -> Self:
        _sorted_unique([role.value for role, _ in self.role_models], "original single roles")
        return self

    def model_for(self, role: Role) -> str | None:
        if role is Role.FORECASTER:
            return self.forecast_model_id
        return next((model for native, model in self.role_models if native is role), None)


class CycleStartedRecordV3(JournalRecord):
    kind: Literal[RecordKind.CYCLE_STARTED] = RecordKind.CYCLE_STARTED
    v: TimingVersion3 = 3
    cycle_id: CycleId
    boundary_exch_ms: ExchMs
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    symbols: Annotated[tuple[PackSymbol, ...], Field(min_length=1, max_length=MAX_PACK_SYMBOLS)]
    providers: Annotated[tuple[ProviderId, ...], Field(min_length=1)]
    horizons_s: Annotated[tuple[StrictInt, ...], Field(min_length=1, max_length=2)]
    pool_min_ok: Annotated[StrictInt, Field(ge=1, le=9)]
    started: ExchangeTimingV1
    forecast_deadline: OriginalDeadlineV1
    original_cycle_policy: CyclePolicySnapshotV1
    original_ensemble_policy: EnsemblePolicySnapshotV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_routing: RoutingSnapshotV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_drift_sigma: Annotated[Decimal, Field(ge=Decimal("0.05"), le=Decimal(2))] | None = (
        Field(default=None, exclude_if=lambda value: value is None)
    )
    original_settings_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_final_book: Literal[RiskBook.PAPER, RiskBook.SIMULATION] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    final_origin: FinalDecisionOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_ensemble_mode: OriginalEnsembleMode | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_single_scope: OriginalSingleScopeV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_configured_ensemble_policy: EnsemblePolicySnapshotV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_call_window: OriginalCallWindowV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, CycleStartedRecordV2)
        if (self.original_ensemble_mode is None) != (
            self.original_configured_ensemble_policy is None
        ):
            raise ValueError("original ensemble mode requires its configured policy")
        single = self.original_single_scope
        if (self.original_ensemble_mode == "SINGLE") != (single is not None):
            raise ValueError("the original SINGLE mode requires its selected scope")
        if single is not None and self.providers != (single.provider_id,):
            raise ValueError("original SINGLE forecasts belong to the chosen provider")
        if self.final_origin is not None and self.original_final_book is not RiskBook.PAPER:
            raise ValueError("original PAPER origin needs the original PAPER book")
        policy = self.original_cycle_policy
        if (
            not policy.enabled
            or self.horizons_s != policy.horizons_s
            or not set(self.symbols) <= set(policy.symbols)
        ):
            raise ValueError("cycle start differs from its original policy")
        captured = (
            self.original_ensemble_policy,
            self.original_routing,
            self.original_drift_sigma,
            self.original_settings_sha256,
        )
        if any(value is None for value in captured) and not all(
            value is None for value in captured
        ):
            raise ValueError("original ensemble settings are one captured policy")
        if self.original_ensemble_policy is not None and (
            self.original_ensemble_policy.forecast_deadline_s != policy.forecast_deadline_s
            or self.original_ensemble_policy.min_ok != self.pool_min_ok
        ):
            raise ValueError("original ensemble policy differs from the cycle")
        return self


class EpisodeOpenedRecord(JournalRecord):
    """Actual ordinary episode opening; a candidate alone is not this event."""

    kind: Literal[RecordKind.EPISODE_OPENED] = RecordKind.EPISODE_OPENED
    v: TimingVersion1 = 1
    cycle_id: CycleId
    episode_id: EpisodeId
    symbol: PackSymbol
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    started_record_hash: Sha256Hex
    candidate_record_hash: Sha256Hex
    t0_next_ms: ExchMs
    deadline: OriginalDeadlineV1
    opened: ExchangeTimingV1
    original_ensemble_policy: EnsemblePolicySnapshotV1
    original_routing: RoutingSnapshotV1
    original_drift_sigma: Annotated[Decimal, Field(ge=Decimal("0.05"), le=Decimal(2))] | None = (
        Field(default=None, exclude_if=lambda value: value is None)
    )
    original_settings_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_final_book: Literal[RiskBook.PAPER, RiskBook.SIMULATION] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    final_origin: FinalDecisionOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_ensemble_mode: OriginalEnsembleMode | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_single_scope: OriginalSingleScopeV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_call_window: OriginalCallWindowV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.episode_id != episode_id_of(self.cycle_id, self.symbol):
            raise ValueError("opened episode differs from cycle and symbol")
        if self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("opened episode pack differs")
        if (self.original_ensemble_mode == "SINGLE") != (self.original_single_scope is not None):
            raise ValueError("opened SINGLE episode requires its selected scope")
        if (self.original_drift_sigma is None) != (self.original_settings_sha256 is None):
            raise ValueError("original drift and settings identity are one captured policy")
        if self.final_origin is not None and self.original_final_book is not RiskBook.PAPER:
            raise ValueError("opened PAPER origin needs the original PAPER book")
        return self


def _canonical_document(document: str, maximum: int) -> bytes:
    raw = document.encode("utf-8")
    if not 0 < len(raw) <= maximum or canonical_bytes(loads_strict(raw)) != raw:
        raise ValueError("original document is not exact bounded canonical JSON")
    return raw


class WorkEvidenceRefV1(RecordModel):
    work_id: WorkId
    call_record_hash: Sha256Hex
    structured_sha256: Sha256Hex


class CoordinatorWorkEvidenceV1(RecordModel):
    """Original non-voting child evidence DATA for one existing family coordinator."""

    declaration_record_hash: Sha256Hex
    coordinator_work_id: WorkId
    children: tuple[WorkEvidenceRefV1, ...]
    material_document: StrictStr
    material_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        raw = _canonical_document(self.material_document, MAX_LINE_BYTES)
        value = loads_strict(raw)
        if (
            not isinstance(value, dict)
            or set(value) != {"workers"}
            or not isinstance(value["workers"], list)
            or len(value["workers"]) != len(self.children)
            or len({item.work_id for item in self.children}) != len(self.children)
            or len({item.call_record_hash for item in self.children}) != len(self.children)
            or self.material_sha256 != sha256(raw).hexdigest()
        ):
            raise ValueError("WORK_COORDINATOR_MATERIAL_REFUSED")
        return self


class ArmingOperationRecordV1(BrainRecord):
    """Core's actual finite ARMING operation, before either original role call."""

    kind: Literal[RecordKind.ARMING_OPERATION] = RecordKind.ARMING_OPERATION
    operation_id: CycleId
    selection: ArmingBookSelection
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    original_call_window: OriginalCallWindowV1
    risk_deadline: OriginalDeadlineV1
    final_deadline: OriginalDeadlineV1
    original_routing: RoutingSnapshotV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("ARMING operation pack differs")
        chains = self.original_routing.to_routing().chains
        if not chains.get(Role.RISK) or not chains.get(Role.FINAL):
            raise ValueError("ARMING needs its actual RISK and FINAL fallback chains")
        return self


class AiCallPlannedRecord(JournalRecord):
    """Original guarded request DATA before queue insertion; never a debit or send."""

    kind: Literal[RecordKind.AI_CALL_PLANNED] = RecordKind.AI_CALL_PLANNED
    v: TimingVersion1 = 1
    provider_id: ProviderId
    request: BrainCallRequest
    request_sha256: Sha256Hex
    prompt_sha256: Sha256Hex
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    round_no: RoundNo
    attempt: AttemptNo
    started_record_hash: Sha256Hex
    episode_opened_record_hash: Sha256Hex | None
    original_deadline: OriginalDeadlineV1
    pack_document: StrictStr
    pack_document_sha256: Sha256Hex
    material_document: StrictStr | None
    material_sha256: Sha256Hex | None
    schema_mode: SchemaMode
    max_entry_deviation: Decimal
    coordinator_work: CoordinatorWorkEvidenceV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    arming: ArmingCallScope | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        request = self.request
        if request.purpose is not CallPurpose.DECISION or self.request_sha256 != request_sha256(
            request
        ):
            raise ValueError("planned request differs from its original native decision request")
        if self.prompt_sha256 != canonical_sha256((request.system_text, request.user_text)):
            raise ValueError("planned prompt differs")
        if self.original_deadline.deadline_utc_ns != request.deadline_utc_ns:
            raise ValueError("planned original deadline differs from request")
        scope = request.cycle_id if self.episode_id is None else self.episode_id
        if request.request_id != request_id_of(
            scope, request.role, self.provider_id, self.attempt, round_no=self.round_no
        ):
            raise ValueError("planned request scope differs")
        if self.arming is not None:
            self._arming_holds()
            return self
        in_episode = request.role in _DISCUSSION_ROLES
        if (
            in_episode != (self.episode_id is not None)
            or in_episode != (self.symbol is not None)
            or in_episode != (self.episode_opened_record_hash is not None)
            or in_episode != (self.round_no != 0)
        ):
            raise ValueError("planned episode binding differs")
        if (
            self.episode_id is not None
            and self.symbol is not None
            and self.episode_id != episode_id_of(request.cycle_id, self.symbol)
        ):
            raise ValueError("planned episode differs from cycle and symbol")
        raw_pack = _canonical_document(self.pack_document, MAX_PACK_BYTES)
        pack = EvidencePack.model_validate_json(raw_pack, strict=True)
        if (
            pack_bytes(pack) != raw_pack
            or self.pack_document_sha256 != sha256(raw_pack).hexdigest()
            or (request.pack_sha256, request.pack_ref) != (pack.content_sha256(), pack.pack_ref)
        ):
            raise ValueError("planned original pack differs")
        self._material_holds(pack, in_episode=in_episode)
        prepare_grounded_context(
            self.provider_id,
            request,
            pack,
            mode=self.schema_mode,
            symbol=self.symbol,
            policy=GroundingPolicy(self.max_entry_deviation),
        )
        return self

    def _arming_holds(self) -> None:
        if (
            self.episode_id is not None
            or self.symbol is not None
            or self.episode_opened_record_hash is not None
            or self.round_no != 0
            or self.material_document is not None
            or self.material_sha256 is not None
            or self.coordinator_work is not None
            or self.arming is None
            or self.started_record_hash != self.arming.operation_record_hash
        ):
            raise ValueError("planned ARMING operation scope differs")
        if (self.request.role is Role.FINAL) != (self.arming.risk_call_record_hash is not None):
            raise ValueError("ARMING FINAL needs its actual RISK answer")
        raw_pack = _canonical_document(self.pack_document, MAX_PACK_BYTES)
        pack = EvidencePack.model_validate_json(raw_pack, strict=True)
        if (
            pack_bytes(pack) != raw_pack
            or self.pack_document_sha256 != sha256(raw_pack).hexdigest()
        ):
            raise ValueError("planned ARMING original pack differs")
        self.arming.restore_call(self.request, provider=self.provider_id, pack=pack)

    def _material_holds(self, pack: EvidencePack, *, in_episode: bool) -> None:
        if (self.material_document is None) != (self.material_sha256 is None) or in_episode != (
            self.material_document is not None
        ):
            raise ValueError("planned original material presence differs")
        if self.material_document is None:
            return
        raw_material = _canonical_document(self.material_document, MAX_LINE_BYTES)
        material = loads_strict(raw_material)
        if self.material_sha256 != sha256(raw_material).hexdigest() or not isinstance(
            material, dict
        ):
            raise ValueError("planned original material differs")
        if (
            material.get("role"),
            material.get("round"),
            material.get("pack_ref"),
            material.get("symbol"),
        ) != (self.request.role.value, self.round_no, pack.pack_ref, self.symbol):
            raise ValueError("planned material subject differs")


class AiDispatchRecordV3(JournalRecord):
    kind: Literal[RecordKind.AI_DISPATCH] = RecordKind.AI_DISPATCH
    v: TimingVersion3 = 3
    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    provider_id: ProviderId
    account_id: AccountId
    model_id: ModelId
    role: Role
    purpose: Literal[CallPurpose.DECISION]
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    prompt_sha256: Sha256Hex
    charter_sha256: Sha256Hex
    context_ref: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
    context_generation: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    context_sha256: Sha256Hex
    deadline_utc_ns: UtcNs
    planned_record_hash: Sha256Hex
    dispatched: ExchangeTimingV1
    coordinator_call_window: OriginalCallWindowV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    arming: ArmingCallScope | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _dispatch_scope_rules(self)
        if self.coordinator_call_window is not None and (
            self.coordinator_call_window.expires_mono_ns
            - self.coordinator_call_window.issued_mono_ns
            > CALL_EXPORT_MAX_LIFETIME_NS
        ):
            raise ValueError("coordinator call window exceeds the existing export lifetime")
        return self


class AiCallRecordV3(JournalRecord):
    kind: Literal[RecordKind.AI_CALL] = RecordKind.AI_CALL
    v: TimingVersion3 = 3
    request_id: RequestId
    cycle_id: CycleId
    episode_id: EpisodeId | None
    symbol: PackSymbol | None
    role: Role
    purpose: Literal[CallPurpose.DECISION]
    round_no: RoundNo
    attempt: AttemptNo
    output_schema_id: SchemaId
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    prompt_sha256: Sha256Hex
    deadline_utc_ns: UtcNs
    result: BrainCallResult
    check: CheckStatus
    check_reason: BrainReason | None
    check_message: MessageText | None
    dispatch_record_hash: Sha256Hex
    received: ExchangeTimingV1

    arming: ArmingCallScope | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, AiCallRecord)
        return self


class DecisionRecordV3(JournalRecord):
    """Timed EARLY publication; explicit non-LIVE version2 remains unchanged."""

    kind: Literal[RecordKind.DECISION] = RecordKind.DECISION
    v: TimingVersion3 = 3
    decision_id: DecisionId
    episode_id: EpisodeId
    cycle_id: CycleId
    mode: DecisionMode
    outcome: OutcomeView
    outcome_sha256: Sha256Hex
    episode_opened_record_hash: Sha256Hex
    final_call_record_hash: Sha256Hex | None
    published: ExchangeTimingV1

    final_origin: FinalDecisionOrigin | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    original_ensemble_mode: OriginalEnsembleMode | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        _existing_record_rules(self, DecisionRecord)
        if self.outcome.final is not None and self.final_call_record_hash is None:
            raise ValueError("a timed FINAL outcome needs its original result reference")
        return self


class AiCallRecordV4(JournalRecord):
    """Core rejected an authenticated answer before its text reached a durable sink.

    This is a completion of the original debit, not a different runner result.
    The original debit and receipt/digest provenance remain explicit; neither
    the answer nor a validator's sampled input is retained here.
    """

    kind: Literal[RecordKind.AI_CALL] = RecordKind.AI_CALL
    v: Literal[4] = 4
    request_id: RequestId
    dispatch_record_hash: Sha256Hex
    dispatch: AiDispatchRecord | AiDispatchRecordV2 | AiDispatchRecordV3
    core_received_utc_ns: UtcNs
    received: ExchangeTimingV1
    result_started_utc_ns: UtcNs
    result_received_utc_ns: UtcNs
    output_sha256: Sha256Hex
    native_result_sha256: Sha256Hex
    check: Literal[CheckStatus.ABSTAIN] = CheckStatus.ABSTAIN
    check_reason: Literal[BrainReason.INVALID_OUTPUT] = BrainReason.INVALID_OUTPUT
    security_code: Literal["SECRET_IN_OUTPUT"] = "SECRET_IN_OUTPUT"
    completion_receipt: ManagementCompletionReceiptV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    native_completion: NativeCallCompletionV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("v", mode="before")
    @classmethod
    def _native_v4(cls, value: object) -> object:
        if type(value) is not int or value != cls.model_fields["v"].default:
            raise ValueError("native Core refusal version4 required")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.request_id != self.dispatch.request_id:
            raise ValueError("Core refusal belongs to its original request")
        if self.native_completion is None and not (
            self.dispatch.at_utc_ns <= self.result_started_utc_ns <= self.result_received_utc_ns
        ):
            raise ValueError("Core refusal keeps the original result receipt binding")
        receipt = self.completion_receipt
        if self.native_completion is not None and (
            not isinstance(self.dispatch, AiDispatchRecordV3)
            or self.dispatch.coordinator_call_window is not None
            or receipt is not None
        ):
            raise ValueError("ordinary completion differs from its original refusal")
        if receipt is None:
            if (
                self.native_completion is None
                and self.result_received_utc_ns > self.core_received_utc_ns
            ):
                raise ValueError("Core refusal keeps the original result receipt binding")
        elif (
            not isinstance(self.dispatch, AiDispatchRecordV2)
            or receipt.native_result_sha256 != self.native_result_sha256
            or receipt.publication.dispatch_record_hash != self.dispatch_record_hash
            or receipt.received.host_utc_ns != self.core_received_utc_ns
        ):
            raise ValueError("management completion receipt differs from its refusal")
        return self


OriginalCompletionReceiptV1 = ManagementCompletionReceiptV1
original_completion_time_reason = management_completion_time_reason


class WorkDeclaredRecordV1(JournalRecord):
    """Exact finite graph and original operation window before any work call I/O."""

    kind: Literal[RecordKind.WORK_DECLARED] = RecordKind.WORK_DECLARED
    v: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    graph: WorkGraphV1
    graph_sha256: Sha256Hex
    source_record_hash: Sha256Hex
    operation_window: OriginalCallWindowV1

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.graph_sha256 != work_graph_sha256(self.graph):
            raise ValueError("WORK_DECLARATION_HASH_REFUSED")
        return self


class AiCallPlannedRecordV2(JournalRecord):
    """Guarded original WORK request and evidence before the existing queue."""

    kind: Literal[RecordKind.AI_CALL_PLANNED] = RecordKind.AI_CALL_PLANNED
    v: Annotated[StrictInt, Field(ge=2, le=2)] = 2
    request: WorkCallRequestV2
    request_sha256: Sha256Hex
    prompt_sha256: Sha256Hex
    pack_document: StrictStr
    pack_document_sha256: Sha256Hex
    schema_mode: SchemaMode
    max_entry_deviation: Decimal
    input_work: CoordinatorWorkEvidenceV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        raw = _canonical_document(self.pack_document, MAX_PACK_BYTES)
        pack = EvidencePack.model_validate_json(raw, strict=True)
        if (
            pack_bytes(pack) != raw
            or self.request_sha256 != request_sha256(self.request)
            or self.prompt_sha256 != self.request.binding.definition.prompt_sha256
            or self.pack_document_sha256 != sha256(raw).hexdigest()
            or (self.request.pack_sha256, self.request.pack_ref)
            != (pack.content_sha256(), pack.pack_ref)
        ):
            raise ValueError("WORK_PLANNED_CONTEXT_REFUSED")
        GroundingPolicy(self.max_entry_deviation)
        return self


class AiDispatchRecordV4(JournalRecord):
    """One WORK debit with its original physical-call window, never a new vote."""

    kind: Literal[RecordKind.AI_DISPATCH] = RecordKind.AI_DISPATCH
    v: Annotated[StrictInt, Field(ge=4, le=4)] = 4
    scope_kind: Literal["WORK"] = "WORK"
    binding: DispatchBindingV2
    declaration_record_hash: Sha256Hex
    planned_record_hash: Sha256Hex
    charter_sha256: Sha256Hex
    context_ref: Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
    context_generation: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    context_sha256: Sha256Hex
    call_window: OriginalCallWindowV1

    @property
    def request_id(self) -> str:
        return self.binding.request_id

    @property
    def cycle_id(self) -> str:
        return self.binding.definition.work.definition.scope.cycle_id

    @property
    def episode_id(self) -> str | None:
        return self.binding.definition.work.definition.scope.episode_id

    @property
    def symbol(self) -> str | None:
        return self.binding.definition.work.definition.scope.symbol

    @property
    def provider_id(self) -> ProviderId:
        return self.binding.definition.work.definition.scope.provider_id

    @property
    def account_id(self) -> str:
        return self.binding.definition.work.definition.scope.account_id

    @property
    def model_id(self) -> str:
        return self.binding.definition.model_id

    @property
    def role(self) -> Role:
        return self.binding.definition.work.definition.role

    @property
    def purpose(self) -> CallPurpose:
        return self.binding.definition.work.definition.scope.purpose

    @property
    def round_no(self) -> int:
        return self.binding.definition.round_no

    @property
    def attempt(self) -> int:
        return self.binding.definition.attempt

    @property
    def output_schema_id(self) -> str:
        return self.binding.definition.output_schema_id

    @property
    def pack_sha256(self) -> str | None:
        return self.binding.definition.work.definition.scope.pack_sha256

    @property
    def pack_ref(self) -> str | None:
        return self.binding.definition.work.definition.scope.pack_ref

    @property
    def prompt_sha256(self) -> str:
        return self.binding.definition.prompt_sha256

    @property
    def deadline_utc_ns(self) -> int:
        return self.binding.definition.work.definition.scope.deadline_utc_ns

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (
            self.purpose is not CallPurpose.DECISION
            or self.output_schema_id == "review.v2"
            or self.call_window.expires_mono_ns - self.call_window.issued_mono_ns
            > CALL_EXPORT_MAX_LIFETIME_NS
        ):
            raise ValueError("WORK_DISPATCH_SCOPE_REFUSED")
        return self


class AiInvocationRecordV4(JournalRecord):
    """Actual WORK frame lineage and original window before protected export."""

    kind: Literal[RecordKind.AI_INVOCATION] = RecordKind.AI_INVOCATION
    v: Annotated[StrictInt, Field(ge=4, le=4)] = 4
    request_id: DispatchId
    context: InvocationMetadataV2
    declaration_record_hash: Sha256Hex
    planned_record_hash: Sha256Hex
    call_window: OriginalCallWindowV1
    call_payload_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (
            self.context.issued_utc_ns != self.at_utc_ns
            or self.context.scope_record_hash != self.declaration_record_hash
            or self.context.work_declared_record_hash != self.declaration_record_hash
            or self.context.probe_only
            or self.call_window.expires_mono_ns - self.call_window.issued_mono_ns
            > CALL_EXPORT_MAX_LIFETIME_NS
        ):
            raise ValueError("WORK_INVOCATION_CONTEXT_REFUSED")
        return self


class WorkCheckedCompletionV1(RecordModel):
    completion_kind: Literal["RESULT"] = "RESULT"
    result: WorkCallResultV2
    check: CheckStatus
    check_reason: BrainReason | None
    check_message: MessageText | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.check is CheckStatus.NOT_CHECKED) == (self.result.outcome is CallOutcome.OK):
            raise ValueError("WORK_RESULT_CHECK_REFUSED")
        if self.check is CheckStatus.ABSTAIN:
            if self.check_reason is None:
                raise ValueError("WORK_RESULT_CHECK_REASON_REQUIRED")
        elif self.check_reason is not None or self.check_message is not None:
            raise ValueError("WORK_RESULT_CHECK_REASON_REFUSED")
        return self


class WorkRefusedCompletionV1(RecordModel):
    completion_kind: Literal["OUTPUT_REFUSED"] = "OUTPUT_REFUSED"
    native_result_sha256: Sha256Hex
    output_sha256: Sha256Hex
    result_started_utc_ns: UtcNs
    result_received_utc_ns: UtcNs
    security_code: Literal["SECRET_IN_OUTPUT"] = "SECRET_IN_OUTPUT"

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.result_started_utc_ns > self.result_received_utc_ns:
            raise ValueError("WORK_NATIVE_CHRONOLOGY_REFUSED")
        return self


class AiCallRecordV5(JournalRecord):
    """Exactly one WORK completion; unsafe native text never reaches this record."""

    kind: Literal[RecordKind.AI_CALL] = RecordKind.AI_CALL
    v: Annotated[StrictInt, Field(ge=5, le=5)] = 5
    request_id: DispatchId
    dispatch_record_hash: Sha256Hex
    dispatch: AiDispatchRecordV4
    invocation_record_hash: Sha256Hex
    completion_receipt: OriginalCompletionReceiptV1
    completion: Annotated[
        WorkCheckedCompletionV1 | WorkRefusedCompletionV1, Field(discriminator="completion_kind")
    ]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        receipt, debit, completion = self.completion_receipt, self.dispatch, self.completion
        publication = receipt.publication
        if (
            self.request_id != debit.request_id
            or publication.dispatch_record_hash != self.dispatch_record_hash
            or publication.invocation_record_hash != self.invocation_record_hash
            or (
                publication.issued_mono_ns,
                publication.expires_mono_ns,
                publication.boot_id,
                publication.time_namespace,
            )
            != (
                debit.call_window.issued_mono_ns,
                debit.call_window.expires_mono_ns,
                debit.call_window.boot_id,
                debit.call_window.time_namespace,
            )
        ):
            raise ValueError("WORK_COMPLETION_LINEAGE_REFUSED")
        if isinstance(completion, WorkCheckedCompletionV1):
            result = completion.result
            if (
                result.request_id != self.request_id
                or (result.provider_id, result.account_id, result.model)
                != (debit.provider_id, debit.account_id, debit.model_id)
                or result.context.dispatch_record_hash != self.dispatch_record_hash
                or result.context.scope_record_hash != debit.declaration_record_hash
                or receipt.native_result_sha256
                != canonical_sha256(result.model_dump(mode="python"))
                or (
                    completion.check is CheckStatus.PARSED
                    and original_completion_time_reason(receipt) is not None
                )
            ):
                raise ValueError("WORK_COMPLETION_RESULT_REFUSED")
        elif completion.native_result_sha256 != receipt.native_result_sha256:
            raise ValueError("WORK_COMPLETION_REFUSAL_REFUSED")
        return self


class ManagementReviewRecordV2(ManagementReviewRecord):
    """An original request carrying its producer's retained native operation cap."""

    v: Literal[2] = 2  # type: ignore[assignment]
    operation_horizon: ManagementOperationHorizonV1 | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _original_horizon(self) -> Self:
        horizon = self.operation_horizon
        if horizon is not None and (
            horizon.original_request_ref != self.scope.original_request_ref
            or horizon.deadline_utc_ns != self.scope.deadline_utc_ns
        ):
            raise ValueError("management horizon and original request differ")
        return self


_BaselineVersion1 = Annotated[StrictInt, Field(ge=1, le=1)]


class BaselineFeatureWitnessV1(RecordModel):
    """Consumed original series facts and actual known-by confirmation; never a new Source."""

    bars_sha256: Sha256Hex
    bar_count: Annotated[StrictInt, Field(ge=1, le=TARGET_HISTORY_HOURS + 1)]
    first_open_ms: ExchMs
    last_open_ms: ExchMs
    stats_sha256: Sha256Hex
    source_mono_before_ns: UtcNs
    source_host_utc_ns: UtcNs
    source_mono_after_ns: UtcNs
    source_corrected_utc_ns: UtcNs
    confirmed: ExchangeTimingV1

    @model_validator(mode="after")
    def _original(self) -> Self:
        if self.source_mono_before_ns > self.source_mono_after_ns:
            raise ValueError("original source bracket is reversed")
        if self.first_open_ms > self.last_open_ms or self.confirmed.exchange_ms is None:
            raise ValueError("feature witness requires a known original confirmation")
        return self


class BaselineSubjectV1(RecordModel):
    symbol: PackSymbol
    horizon_s: HorizonS
    session_group: SessionGroup
    feature_witness: BaselineFeatureWitnessV1 | None
    target: DirectionTargetPayloadV1 | None
    climatology: BaselineForecastV1 | BaselineUnavailable
    momentum: BaselineForecastV1 | BaselineUnavailable

    @model_validator(mode="after")
    def _scope(self) -> Self:
        if self.horizon_s not in (3600, 14400):
            raise ValueError("baseline scope requires one or four hours")
        if (
            self.climatology.baseline is not BaselineId.CLIMATOLOGY
            or self.momentum.baseline is not BaselineId.NAIVE_MOMENTUM
        ):
            raise ValueError("baseline identities differ")
        if self.target is not None and self.target.horizon_s != self.horizon_s:
            raise ValueError("baseline target horizon differs")
        return self


class BaselineCohortRecord(JournalRecord):
    """Original pack cut and actual computation point; physical prefix governs observability."""

    kind: Literal[RecordKind.BASELINE_COHORT] = RecordKind.BASELINE_COHORT
    v: _BaselineVersion1 = 1
    boundary_exch_ms: ExchMs
    pack_sha256: Sha256Hex
    pack_ref: PackRef
    source_tip_hash: Sha256Hex
    policy: BaselinePolicyV1
    captured: ExchangeTimingV1
    produced: ExchangeTimingV1
    subjects: Annotated[tuple[BaselineSubjectV1, ...], Field(min_length=1, max_length=16)]

    @model_validator(mode="after")
    def _original(self) -> Self:
        if self.pack_ref != pack_ref_of(self.pack_sha256):
            raise ValueError("baseline pack reference differs")
        keys = tuple((s.symbol, s.horizon_s) for s in self.subjects)
        if (
            keys != tuple(sorted(set(keys)))
            or len({s.symbol for s in self.subjects}) > MAX_PACK_SYMBOLS
        ):
            raise ValueError("baseline cohort subjects differ")
        for subject in self.subjects:
            if subject.horizon_s not in self.policy.horizons_s:
                raise ValueError("baseline cohort policy differs")
            target, witness = subject.target, subject.feature_witness
            if target is not None and (
                witness is None
                or self.captured.exchange_ms is None
                or target.as_of_ms != self.captured.exchange_ms
            ):
                raise ValueError("baseline target lacks its original known capture")
            if target is not None and (
                self.produced.exchange_ms is None
                or (target.receipt_ms, target.recorded_ms)
                != (self.produced.exchange_ms, self.produced.exchange_ms)
            ):
                raise ValueError("baseline target differs from its actual computation observation")
            if witness is not None and witness.confirmed != self.captured:
                raise ValueError("baseline feature confirmation differs from pack capture")
            for forecast in (subject.climatology, subject.momentum):
                if isinstance(forecast, BaselineForecastV1):
                    f = forecast.features
                    if witness is None or (
                        f.pack_sha256,
                        f.pack_ref,
                        f.symbol,
                        forecast.horizon_s,
                    ) != (self.pack_sha256, self.pack_ref, subject.symbol, subject.horizon_s):
                        raise ValueError("baseline forecast original pack differs")
                    if (
                        f.as_of_exch_ms != self.captured.exchange_ms
                        or forecast.source.prefix_sha256 != self.source_tip_hash
                    ):
                        raise ValueError("baseline forecast original cut differs")
        return self


class BaselineOutcomeRecord(JournalRecord):
    kind: Literal[RecordKind.BASELINE_OUTCOME] = RecordKind.BASELINE_OUTCOME
    v: _BaselineVersion1 = 1
    cohort_record_hash: Sha256Hex
    symbol: PackSymbol
    horizon_s: HorizonS
    label: DirectionLabelPayloadV1
    evidence: BaselineLabelEvidenceV1
    available: ExchangeTimingV1
    source_sha256: Sha256Hex

    @model_validator(mode="after")
    def _source(self) -> Self:
        if (
            self.horizon_s not in (3600, 14400)
            or self.available.exchange_ms is None
            or self.available.observation is None
        ):
            raise ValueError("baseline outcome requires actual known publication")
        if (
            self.evidence.page.symbol != self.symbol
            or self.evidence.page.requested_limit != self.horizon_s // 60
        ):
            raise ValueError("baseline outcome original page scope differs")
        if self.evidence.completion_mono_ns > self.available.observation.monotonic_ns:
            raise ValueError("baseline availability precedes actual completion")
        if self.available.exchange_ms < self.label.ready_ms:
            raise ValueError("baseline availability precedes its final target horizon")
        if (
            self.evidence.schedule_observed_mono_ns is not None
            and self.evidence.schedule_observed_mono_ns > self.available.observation.monotonic_ns
        ):
            raise ValueError("baseline availability precedes schedule observation")
        if self.source_sha256 != self.evidence.sha256():
            raise ValueError("baseline outcome source digest differs")
        return self


class BaselineModelRecord(JournalRecord):
    kind: Literal[RecordKind.BASELINE_MODEL] = RecordKind.BASELINE_MODEL
    v: _BaselineVersion1 = 1
    fit: MomentumFitV1
    fit_sha256: Sha256Hex
    published: ExchangeTimingV1

    @model_validator(mode="after")
    def _publication(self) -> Self:
        if self.fit_sha256 != self.fit.sha256():
            raise ValueError("baseline model digest differs")
        at = self.published.exchange_ms
        available = self.fit.source.available_exch_ms
        if at is not None and available is not None and at < available:
            raise ValueError("baseline model publication precedes its input")
        return self


class BaselineScoreRecord(JournalRecord):
    kind: Literal[RecordKind.BASELINE_SCORE] = RecordKind.BASELINE_SCORE
    v: _BaselineVersion1 = 1
    baseline: BaselineId
    symbol: PackSymbol | None
    target_version: _BaselineVersion1 = 1
    horizon_s: HorizonS
    source_tip_hash: Sha256Hex
    input_sha256: Sha256Hex
    as_of_ms: ExchMs
    published: ExchangeTimingV1
    score: BaselineScoreV1
    score_sha256: Sha256Hex

    @model_validator(mode="after")
    def _score(self) -> Self:
        if (
            self.horizon_s not in (3600, 14400)
            or self.score.baseline is not self.baseline
            or self.score_sha256 != self.score.sha256()
        ):
            raise ValueError("baseline score scope/digest differs")
        if self.published.exchange_ms is not None and self.published.exchange_ms < self.as_of_ms:
            raise ValueError("baseline score publication precedes its source cut")
        return self


class RiskRefRecordV1(JournalRecord):
    """Original Risk result bound to a physical FINAL and decision, not order authority.

    ``verdict_hash`` is the RiskVerdict's existing native identifier. The view is
    its existing D-02 projection: fractions, R and closed codes, never balances.
    Missing native risk-record/limit facts stay absent rather than fabricated.
    """

    kind: Literal[RecordKind.RISK_REF] = RecordKind.RISK_REF
    v: Literal[1] = 1
    decision_id: DecisionId
    decision_record_hash: Sha256Hex
    final_call_record_hash: Sha256Hex
    intent_id: Annotated[StrictStr, Field(pattern=r"^ti_[0-9A-HJKMNP-TV-Z]{26}$")]
    book: RiskBook
    venue: ContractVenue
    verdict_hash: Sha256Hex
    limit_set_hash: Sha256Hex | None
    inputs_hash: Sha256Hex
    engine_version: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    dry_run: StrictBool
    view: AiRiskView

    @classmethod
    def of(
        cls,
        intent: TradeIntent,
        verdict: RiskVerdict,
        *,
        decision_record_hash: str,
        final_call_record_hash: str,
        at_utc_ns: int,
    ) -> Self:
        """Borrow the same actual returned verdict; no recomputation or receipt mint."""
        if (
            intent.decision_id is None
            or verdict.intent_id != intent.intent_id
            or verdict.book is not intent.book
            or verdict.venue is not intent.venue
        ):
            raise ValueError("original Risk verdict differs from its brain intent")
        return cls(
            at_utc_ns=at_utc_ns,
            decision_id=intent.decision_id,
            decision_record_hash=decision_record_hash,
            final_call_record_hash=final_call_record_hash,
            intent_id=verdict.intent_id,
            book=verdict.book,
            venue=verdict.venue,
            verdict_hash=verdict.verdict_hash,
            limit_set_hash=verdict.limit_set_hash,
            inputs_hash=verdict.inputs_hash,
            engine_version=verdict.engine_version,
            dry_run=verdict.dry_run,
            view=AiRiskView.of(verdict),
        )


RECORD_MODELS: Final[Mapping[RecordKind, type[JournalRecord]]] = MappingProxyType(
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
        RecordKind.AI_DISPATCH: AiDispatchRecord,
        RecordKind.CYCLE_FINISHED: CycleFinishedRecord,
        RecordKind.AI_INVOCATION: AiInvocationRecord,
        RecordKind.ACCOUNT_OPERATION: AccountOperationRecordV1,
        RecordKind.CANARY_VERDICT: CanaryVerdictRecordV1,
        RecordKind.INSTALLATION_OBSERVATION: InstallationObservationRecordV1,
        RecordKind.VERSION_STATUS_CONSUMPTION: VersionStatusConsumptionRecordV1,
        RecordKind.MANAGEMENT_REVIEW: ManagementReviewRecord,
        RecordKind.EPISODE_OPENED: EpisodeOpenedRecord,
        RecordKind.AI_CALL_PLANNED: AiCallPlannedRecord,
        RecordKind.ARMING_OPERATION: ArmingOperationRecordV1,
        RecordKind.DAILY_SNAPSHOT_PLANNED: DailySnapshotPlannedRecord,
        RecordKind.BASELINE_COHORT: BaselineCohortRecord,
        RecordKind.BASELINE_OUTCOME: BaselineOutcomeRecord,
        RecordKind.BASELINE_MODEL: BaselineModelRecord,
        RecordKind.BASELINE_SCORE: BaselineScoreRecord,
        RecordKind.WORK_DECLARED: WorkDeclaredRecordV1,
        RecordKind.RISK_REF: RiskRefRecordV1,
    }
)
"""The model of every record kind; a kind without a model is a test failure."""


RECORD_READER_REVISION: Final = 10
"""Closed-kind reader revision, not a native release/readiness fact.

Revision10 is the explicit registered pair union: original timing, Daily publication,
Core output refusal,
native expected charter binding, original MANAGEMENT operation horizon, four baseline records
ordinary label evidence/publication and hypothetical FINAL event labels.
RISK_REF/version1 adds the original Risk verdict's safe audit projection,
without financial authority.
All prior reader8/9 pairs remain supported; the ordinal alone is not native admission proof.
Its exact closed pair capability must be combined with the released ordinary timing pairs.
Revision9 also reads explicit MANAGEMENT requests and AI_DISPATCH/AI_CALL/version2.
Revision8 also reads INSTALLATION_OBSERVATION and VERSION_STATUS_CONSUMPTION/version1.
Revision7 also reads CANARY_VERDICT/version1, a historical native disposition.
Revision5 also reads AI_INVOCATION/version2, the explicit P6 Core context.
Revision4 also reads BRAIN_ADMIN/version2 (brain.account.add with its vendor plan).
Revision3 also reads CYCLE_STARTED/version2 with original pool policy.
Revision2 reads the18old kind/version1 pairs, CYCLE_FINISHED/version2 and CHECKPOINT/version2.
A revision2 reader refuses BAD_RECORD (unsupported native kind/version pair); rollback is HOLD.
A revision1 reader refuses UNKNOWN_KIND; real installer/rollback integration
must bind this capability before accepting a release that writes terminals.
"""
RECORD_PAIRS: Final[Mapping[tuple[RecordKind, int], type[JournalRecord]]] = MappingProxyType(
    {
        **{(kind, model.model_fields["v"].default): model for kind, model in RECORD_MODELS.items()},
        (RecordKind.DECISION, 2): DecisionRecordV2,
        (RecordKind.CHECKPOINT, TERMINAL_RECORD_VERSION): CheckpointRecordV2,
        (RecordKind.CYCLE_STARTED, TERMINAL_RECORD_VERSION): CycleStartedRecordV2,
        (RecordKind.BRAIN_ADMIN, TERMINAL_RECORD_VERSION): BrainAdminRecordV2,
        (RecordKind.AI_DISPATCH, 2): AiDispatchRecordV2,
        (RecordKind.AI_CALL, 2): AiCallRecordV2,
        (RecordKind.AI_INVOCATION, 3): AiInvocationRecordV3,
        (RecordKind.CYCLE_STARTED, 3): CycleStartedRecordV3,
        (RecordKind.AI_DISPATCH, 3): AiDispatchRecordV3,
        (RecordKind.AI_CALL, 3): AiCallRecordV3,
        (RecordKind.DECISION, 3): DecisionRecordV3,
        (RecordKind.WEIGHT_SNAPSHOT, 2): WeightSnapshotRecordV2,
        (RecordKind.CALIBRATION_SNAPSHOT, 2): CalibrationSnapshotRecordV2,
        (RecordKind.AI_CALL, 4): AiCallRecordV4,
        (RecordKind.MANAGEMENT_REVIEW, 2): ManagementReviewRecordV2,
        (RecordKind.OUTCOME_LABEL, 2): OutcomeLabelRecordV2,
        (RecordKind.OUTCOME_LABEL, 3): OutcomeLabelRecordV3,
        (RecordKind.AI_CALL_PLANNED, 2): AiCallPlannedRecordV2,
        (RecordKind.AI_DISPATCH, 4): AiDispatchRecordV4,
        (RecordKind.AI_INVOCATION, 4): AiInvocationRecordV4,
        (RecordKind.AI_CALL, 5): AiCallRecordV5,
    }
)
"""Exact closed native pairs.

CHECKPOINT, CYCLE_STARTED, BRAIN_ADMIN and non-LIVE DECISION support version2.
"""


def record_capability_sha256() -> str:
    """Identity of compiled closed kind/version pairs; no release/rollback authority."""
    return canonical_sha256(
        {
            "reader_revision": RECORD_READER_REVISION,
            "kind_versions": tuple(sorted((kind.value, version) for kind, version in RECORD_PAIRS)),
        }
    )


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


def chain(prev_hash: str, record: JournalRecord) -> str:
    """The ``record_hash`` of ``record`` after ``prev_hash``: the SHA-256 of the canonical JSON of
    ``{"prev_hash": prev_hash, "record": record}``.

    Raises:
        ValueError: ``prev_hash`` is not 64 lower-case hex characters.
        TypeError: ``record`` is not a ``JournalRecord``.
    """
    if not isinstance(record, JournalRecord):
        raise TypeError("record must be a JournalRecord")
    given: object = prev_hash
    if not isinstance(given, str) or _SHA256.fullmatch(given) is None:
        raise ValueError("prev_hash is 64 lower-case hex characters")
    return canonical_sha256({"prev_hash": prev_hash, "record": record.body()})


@dataclass(frozen=True, slots=True)
class JournalEntry:
    """One line of the journal: the hash before it, the record, and its own hash."""

    prev_hash: str
    record: JournalRecord
    record_hash: str

    @classmethod
    def seal(cls, prev_hash: str, record: JournalRecord) -> Self:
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


def work_call_export(
    original: JournalEntry,
    dispatched: JournalEntry,
    invoked: JournalEntry,
    publication: InvocationPublication,
) -> dict[str, object]:
    """Bind original WORK export DATA; filesystem/physical prefix custody stays with owners."""
    declaration, debit, invocation = original.record, dispatched.record, invoked.record
    if not (
        isinstance(declaration, WorkDeclaredRecordV1)
        and isinstance(debit, AiDispatchRecordV4)
        and isinstance(invocation, AiInvocationRecordV4)
    ):
        raise TypeError("WORK_COMPLETION_BINDING_REFUSED")
    validate_dispatch_binding(declaration.graph, debit.binding)
    context, window, operation = invocation.context, debit.call_window, declaration.operation_window
    if (
        debit.declaration_record_hash != original.record_hash
        or invocation.declaration_record_hash != original.record_hash
        or invocation.request_id != debit.request_id
        or invocation.planned_record_hash != debit.planned_record_hash
        or invocation.call_window != window
        or context.work_declared_record_hash != original.record_hash
        or context.dispatch_record_hash != dispatched.record_hash
        or context.expected_charter_sha256 != debit.charter_sha256
        or (
            context.provider_id,
            context.episode_id,
            context.output_schema_id,
            context.deadline_utc_ns,
        )
        != (debit.provider_id, debit.episode_id, debit.output_schema_id, debit.deadline_utc_ns)
        or publication.dispatch_record_hash != dispatched.record_hash
        or publication.invocation_record_hash != invoked.record_hash
        or publication.call_payload_sha256 != invocation.call_payload_sha256
        or (
            publication.issued_mono_ns,
            publication.expires_mono_ns,
            publication.boot_id,
            publication.time_namespace,
        )
        != (window.issued_mono_ns, window.expires_mono_ns, window.boot_id, window.time_namespace)
        or (window.boot_id, window.time_namespace) != (operation.boot_id, operation.time_namespace)
        or not operation.issued_mono_ns
        <= window.issued_mono_ns
        < window.expires_mono_ns
        <= operation.expires_mono_ns
        or publication.context_ref
        != f"calls/{context.call_id}.{invocation.call_payload_sha256}.json"
    ):
        raise ValueError("WORK_COMPLETION_BINDING_REFUSED")
    document: dict[str, object] = {
        "format": "brain.account-work-call-context.v1",
        "call_id": context.call_id,
        "call_payload_sha256": invocation.call_payload_sha256,
        "provider_id": context.provider_id.value,
        "runner_uid": context.runner_uid,
        "account_id": debit.account_id,
        "kind": context.kind.value,
        "model": debit.model_id,
        "episode_id": context.episode_id,
        "boot_id": window.boot_id,
        "time_namespace": window.time_namespace,
        "issued_mono_ns": window.issued_mono_ns,
        "expires_mono_ns": window.expires_mono_ns,
        "start_nonce": context.start_nonce,
        "request_sha256": context.request_sha256,
        "dispatch_record_hash": dispatched.record_hash,
        "invocation_record_hash": invoked.record_hash,
        "request_id": debit.request_id,
        "work_declared_record_hash": original.record_hash,
        "work_id": debit.binding.definition.work.work_id,
        "dispatch_binding_sha256": canonical_sha256(debit.binding.model_dump(mode="python")),
        "planned_record_hash": debit.planned_record_hash,
    }
    if publication.context_sha256 != sha256(call_export_bytes(document)).hexdigest():
        raise ValueError("WORK_COMPLETION_BINDING_REFUSED")
    return document


def management_call_export(
    original: JournalEntry,
    dispatched: JournalEntry,
    invoked: JournalEntry,
    publication: InvocationPublication,
) -> dict[str, object]:
    """Bind original export DATA to the original durable MANAGEMENT prefix.

    Physical prefix order and filesystem custody are checked by each owner at its
    boundary. No request text, nonce, window or publication is recreated here.
    """
    request, debit, invocation = original.record, dispatched.record, invoked.record
    if not (
        isinstance(request, ManagementReviewRecordV2)
        and isinstance(debit, AiDispatchRecordV2)
        and isinstance(invocation, AiInvocationRecordV3)
        and request.operation_horizon is not None
        and invocation.call_payload_sha256 is not None
    ):
        raise ValueError("MANAGEMENT_COMPLETION_BINDING_REFUSED")
    context, horizon = invocation.context, request.operation_horizon
    if not (
        request.request_id == debit.request_id == invocation.request_id
        and request.scope == debit.scope
        and (request.provider_id, request.account_id, request.model_id, request.attempt)
        == (debit.provider_id, debit.account_id, debit.model_id, debit.attempt)
        and request.request_sha256 == context.request_sha256
        and context.scope_record_hash == original.record_hash
        and context.dispatch_record_hash == dispatched.record_hash
        and context.expected_charter_sha256 == debit.charter_sha256
        and context.provider_id is debit.provider_id
        and context.runner_uid == UID_OF[debit.provider_id] + 30
        and context.episode_id == debit.episode_id
        and context.output_schema_id == debit.output_schema_id == "review.v2"
        and context.kind is InvocationKind.FINAL
        and context.deadline_utc_ns == debit.deadline_utc_ns == horizon.deadline_utc_ns
        and not context.probe_only
        and publication.dispatch_record_hash == dispatched.record_hash
        and publication.invocation_record_hash == invoked.record_hash
        and publication.call_payload_sha256 == invocation.call_payload_sha256
        and (publication.boot_id, publication.time_namespace)
        == (horizon.boot_id, horizon.time_namespace)
        and horizon.issued_mono_ns
        <= publication.issued_mono_ns
        < publication.expires_mono_ns
        <= horizon.deadline_mono_ns
        and publication.context_ref
        == f"calls/{context.call_id}.{invocation.call_payload_sha256}.json"
    ):
        raise ValueError("MANAGEMENT_COMPLETION_BINDING_REFUSED")
    document: dict[str, object] = {
        "format": "brain.account-call-context.v1",
        "call_id": context.call_id,
        "call_payload_sha256": invocation.call_payload_sha256,
        "provider_id": context.provider_id.value,
        "runner_uid": context.runner_uid,
        "account_id": debit.account_id,
        "kind": context.kind.value,
        "model": debit.model_id,
        "episode_id": context.episode_id,
        "boot_id": publication.boot_id,
        "time_namespace": publication.time_namespace,
        "issued_mono_ns": publication.issued_mono_ns,
        "expires_mono_ns": publication.expires_mono_ns,
        "start_nonce": context.start_nonce,
        "request_sha256": context.request_sha256,
        "dispatch_record_hash": dispatched.record_hash,
        "invocation_record_hash": invoked.record_hash,
    }
    if sha256(call_export_bytes(document)).hexdigest() != publication.context_sha256:
        raise ValueError("MANAGEMENT_COMPLETION_BINDING_REFUSED")
    return document


def _record_of(tree: object, position: int) -> JournalRecord:
    if not isinstance(tree, dict):
        raise ChainError(position, ChainFault.BAD_RECORD, "the record is not an object")
    kind_value = tree.get("kind")
    kind = next((item for item in RecordKind if item.value == kind_value), None)
    if kind is None:
        raise ChainError(position, ChainFault.UNKNOWN_KIND, "not a record kind")
    version = tree.get("v")
    if type(version) is not int:
        raise ChainError(position, ChainFault.BAD_RECORD, "native version required")
    model = RECORD_PAIRS.get((kind, version))
    if model is None:
        raise ChainError(position, ChainFault.BAD_RECORD, "unsupported native kind/version pair")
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
