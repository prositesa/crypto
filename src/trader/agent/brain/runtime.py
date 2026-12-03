"""B7 actual Core-owned queue, durable admission and consume-once result pipeline.

Only the privileged native listener supplies sessions. Transport/charter/scanner
ports are trusted composition seams, not authentication attestations. Production
composition supplies no charter callback until its real SAFE BOX owner exists.
No model/account selection by a runner, implicit retry, order or risk authority.
The active account comes only from the journal's AccountBook (BrainAdmin writes).
Admin relay frames (sign-in, sign-out) wait in memory for the CURRENT runner only;
a pasted code is never journaled, logged or kept after its frame is sent.
"""

from __future__ import annotations

import asyncio
import heapq
import re
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, replace
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol, TypeVar, cast
from urllib.parse import urlsplit

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import BudgetRefusedError, CallBudget, SlotLifetime
from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader.agent.brain.check import OutputCheck
from trader.agent.brain.completion import ordinary_native_binding
from trader.agent.brain.duration_projection import DurationProjection, DurationProjectionError
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import ProviderBook
from trader.agent.brain.routing import DecisionRoute, ForecastRoute
from trader.agent.brain.settings import BrainSettings
from trader_domain.brain_canary import CANARY_SCHEMA_ID, canary_schema_bytes
from trader_domain.brain_catalog import LOCAL_ROLES, UID_OF, ProviderId, Role
from trader_domain.brain_ensemble import RoleRouting, SeatState
from trader_domain.brain_ids import (
    MAX_INT64,
    CurrentStatusOperationData,
    current_status_operation_id_of,
)
from trader_domain.brain_invocation import (
    INVOCATION_ROLES,
    PROBE_INVOCATION_KINDS,
    InvocationIntent,
    InvocationKind,
    OriginalCallWindowV1,
    invocation_id_of,
    invocation_schema_allowed,
)
from trader_domain.brain_invocation import InvocationPublication as _InvocationPublication
from trader_domain.brain_management_context import PreparedManagementContext
from trader_domain.brain_outputs import (
    DEFAULT_GROUNDING,
    Abstain,
    AdvisorV1,
    DecisionV1,
    DecisionV2,
    ForecastV1,
    GroundingPolicy,
    Parsed,
    SchemaMode,
    parse_output,
    schema_bytes,
    structured_view,
)
from trader_domain.brain_pack import EvidencePack, pack_bytes
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallPlannedRecord,
    AiCallPlannedRecordV2,
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiCallRecordV4,
    AiCallRecordV5,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    AiInvocationRecord,
    AiInvocationRecordV3,
    AiInvocationRecordV4,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CandidateRecord,
    CheckStatus,
    CoordinatorWorkEvidenceV1,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    DisabledReason,
    EpisodeOpenedRecord,
    ExchangeTimingV1,
    FinalDecisionOrigin,
    GateVerdict,
    JournalEntry,
    ManagementCompletionReceiptV1,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
    NativeAiCall,
    NativeAiDispatch,
    OriginalDeadlineV1,
    ProviderBookState,
    ProviderStateRecord,
    RecordedClockObservationV1,
    SecurityEventKind,
    SecurityEventRecord,
    WorkCheckedCompletionV1,
    WorkDeclaredRecordV1,
    WorkEvidenceRefV1,
    WorkRefusedCompletionV1,
    management_call_export,
    management_completion_time_reason,
    work_call_export,
)
from trader_domain.brain_specs import ProviderSpec, model_accepted, paste_code_accepted
from trader_domain.brain_wire import (
    SIGNIN_FINAL_STATES,
    AccountOperationLookupControlV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
    InvocationMetadataV1,
    InvocationMetadataV2,
    LinkFrame,
    LinkVerb,
    ManagementCallRequest,
    NativeBrainInvocation,
    NativeBrainRequest,
    ProviderStatusReport,
    RunnerHello,
    SignInCancel,
    SignInCode,
    SignInEvent,
    SignInStart,
    SignInState,
    SignOut,
    StateEffect,
    WorkCallCancelV2,
    WorkCallRequestV2,
    WorkCallResultV2,
    WorkInvocationV2,
    native_request,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.brain_work import (
    DispatchBindingV2,
    WorkGraphV1,
    WorkItemV1,
    WorkScopeV1,
    validate_dispatch_binding,
    work_graph_sha256,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.charter import CharterDigest
from trader_domain.clock import NS_PER_S, Clock, ClockBracketRead

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_domain.clock_service import OwnedExchangeObservation
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.risk_intent import RiskBook

_TaskValue = TypeVar("_TaskValue")
InvocationPublication = _InvocationPublication

_FAULT_TRIP = 3
_MODEL_KEY_FIELDS = 2
_TREE_SHA256_LENGTH: Final = 64
_STATUS_HOST_CAP: Final = 3  # AMENDMENT6: shared actual attestd/helper host ceiling.
_STATUS_PENDING_FIELDS: Final = 2  # Original (Session, intent) binding shape.
_RELAY_VERBS: Final = frozenset(
    {
        LinkVerb.SIGNIN_START,
        LinkVerb.SIGNIN_CODE,
        LinkVerb.SIGNIN_CANCEL,
        LinkVerb.SIGNOUT,
        LinkVerb.ACCOUNT_CHECK,
    }
)

# AMENDMENT6 moves brn peers30 above the unchanged provider CLI uid table.
RUNNER_UID_OF = MappingProxyType({provider: uid + 30 for provider, uid in UID_OF.items()})


class RuntimeRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _StatusCapacityError(RuntimeRefusedError):
    def __init__(self) -> None:
        super().__init__("STATUS_CAPACITY_UNAVAILABLE")


class StatusContextIOError(RuntimeRefusedError):
    """The concrete publisher cannot confirm its owned STATUS filesystem effect."""

    def __init__(self) -> None:
        super().__init__("STATUS_CONTEXT_IO_UNCONFIRMED")


@dataclass(frozen=True, slots=True)
class StatusIntent:
    """Actual publisher metadata; never execution, delivery or sign-in evidence."""

    provider_id: ProviderId
    account_id: str
    session_id: str
    operation_id: str
    context_ref: str
    context_sha256: str
    start_nonce: str
    issued_mono_ns: int
    expires_mono_ns: int

    def __post_init__(self) -> None:
        if type(self.provider_id) is not ProviderId:
            raise RuntimeRefusedError("STATUS_INTENT_REFUSED")
        for value, pattern in (
            (self.account_id, r"acc_[0-9A-HJKMNP-TV-Z]{26}"),
            (self.session_id, r"sgn_[0-9A-HJKMNP-TV-Z]{26}"),
            (self.operation_id, r"[0-9a-f]{64}"),
            (self.context_sha256, r"[0-9a-f]{64}"),
            (self.start_nonce, r"[0-9a-f]{32}"),
        ):
            if type(value) is not str or re.fullmatch(pattern, value) is None:
                raise RuntimeRefusedError("STATUS_INTENT_REFUSED")
        if (
            type(self.context_ref) is not str
            or self.context_ref != f"status/{self.provider_id.value}.json"
            or type(self.issued_mono_ns) is not int
            or type(self.expires_mono_ns) is not int
            or not 0 <= self.issued_mono_ns < self.expires_mono_ns <= 2**63 - 1
            or self.expires_mono_ns - self.issued_mono_ns > 300000 * 1_000_000
        ):
            raise RuntimeRefusedError("STATUS_INTENT_REFUSED")


class StatusContextOwner(Protocol):
    """Core-only publication/retirement owner; no STATUS execution port yet."""

    @property
    def clock(self) -> Clock: ...

    @property
    def journal(self) -> BrainJournal: ...

    def publish_post_signin_status(
        self, runner: Session, core_signin_session_id: str, *, deadline_utc_ns: int | None = None
    ) -> StatusIntent: ...

    def check_status(self, intent: StatusIntent) -> None: ...

    def retire_status(
        self, provider: ProviderId, session_id: str, operation_id: str, context_sha256: str
    ) -> None: ...


class InstallationHeldError(RuntimeRefusedError):
    """Transient observed-installation admission hold; never runtime corruption."""

    def __init__(self) -> None:
        super().__init__("INSTALLATION_UNAVAILABLE")


class InstallationAdmissionOwner(Protocol):
    """Bound Core service; its actual protected reader rechecks every admission."""

    @property
    def clock(self) -> Clock: ...

    def check(self, provider: ProviderId) -> None: ...


class RunnerChannel(Protocol):
    async def send(self, frame: LinkFrame) -> None: ...


class InvocationContextPublisher(Protocol):
    """Trusted Core composition; a publication failure prevents delivery."""

    @property
    def clock(self) -> Clock: ...

    def publish_invocation(
        self, frame: NativeBrainInvocation, dispatch: JournalEntry, invocation: JournalEntry
    ) -> InvocationPublication | None: ...


class LoginContextRetirer(Protocol):
    """Same Core owner; retiring a permit does not certify helper cleanup."""

    @property
    def clock(self) -> Clock: ...

    def retire_login(self, provider: ProviderId, core_signin_session_id: str) -> None: ...


@dataclass(frozen=True, slots=True, repr=False)
class Session:
    provider_id: ProviderId
    peer_uid: int
    hello: RunnerHello
    channel: RunnerChannel
    attached_utc_ns: int


@dataclass(frozen=True, slots=True, repr=False)
class BrainJob:
    provider_id: ProviderId
    request: NativeBrainRequest
    episode_id: str | None
    symbol: str | None
    round_no: int
    attempt: int
    pack: EvidencePack | None
    probe_echo: str | None
    invocation: InvocationIntent | None = None
    management: PreparedManagementContext | None = None
    plan: AiCallPlannedRecord | None = None
    work_plan: AiCallPlannedRecordV2 | None = None


@dataclass(frozen=True, slots=True, repr=False)
class CallReceipt:
    result: BrainCallResult
    parsed: Parsed | Abstain | None
    journal_hash: str


@dataclass(slots=True, repr=False)
class _Queued:
    job: BrainJob
    future: asyncio.Future[CallReceipt]
    retry_utc_ns: int = 0
    retry_mono_ns: int | None = None
    charter_deadline_mono_ns: int | None = None
    planned_record_hash: str | None = None
    final_origin: FinalDecisionOrigin | None = None
    original_call_window: OriginalCallWindowV1 | None = None


@dataclass(slots=True, repr=False)
class _Pending:
    queued: _Queued
    session: Session
    debit: NativeAiDispatch
    check: OutputCheck | None
    completed_status: _CompletedStatus | _CurrentCompletedStatus | None = None
    invocation: NativeBrainInvocation | None = None
    publication: InvocationPublication | None = None
    effect_closed: bool = False
    unproven_result_sha256: str | None = None

    def retain_publication(
        self, invocation: NativeBrainInvocation, publication: InvocationPublication | None
    ) -> None:
        self.invocation, self.publication = invocation, publication


class _StatusPhase(StrEnum):
    QUEUED = "QUEUED"
    SENDING = "SENDING"
    SENT = "SENT"
    REPORTED = "REPORTED"
    CANCELLING = "CANCELLING"
    UNKNOWN = "UNKNOWN"


@dataclass(slots=True, repr=False)
class _StatusExchange:
    session: Session
    intent: StatusIntent
    issued_utc_ns: int
    phase: _StatusPhase = _StatusPhase.QUEUED
    report: AccountStatusReportV1 | None = None
    cancel_sent: bool = False


@dataclass(frozen=True, slots=True, repr=False)
class _CompletedStatus:
    session: Session
    intent: StatusIntent
    report: AccountStatusReportV1


@dataclass(slots=True, repr=False)
class _SignIn:
    session_id: str
    provider_id: ProviderId
    account_id: str
    runner: Session
    state: SignInState
    url: str | None = None
    user_code: str | None = None
    needs_paste: bool = False
    expires_utc_ns: int | None = None
    status_intent: StatusIntent | None = None


@dataclass(frozen=True, slots=True)
class SignInView:
    """What the portal may see of one sign-in: never the code, the PTY or a token."""

    session_id: str
    provider_id: ProviderId
    account_id: str
    state: SignInState
    url: str | None
    user_code: str | None
    needs_paste: bool
    expires_utc_ns: int | None


def _request(value: object) -> NativeBrainRequest:
    try:
        return native_request(value)
    except (ValueError, TypeError):
        raise RuntimeRefusedError("NATIVE_REQUEST_REQUIRED") from None


class AccountOperationHeldError(RuntimeRefusedError):
    """Known original unrecovered/pending business, not an owner or custody failure."""

    def __init__(self) -> None:
        super().__init__("ACCOUNT_CONTEXT_UNAVAILABLE")


@dataclass(frozen=True, slots=True, repr=False)
class CurrentStatusIntent:
    """Closed STARTUP metadata; only its original native owner may consume it."""

    operation: CurrentStatusOperationData
    context_ref: str
    context_sha256: str
    observed_installation_sha256: str
    issued_mono_ns: int
    expires_mono_ns: int

    def __post_init__(self) -> None:
        current_status_operation_id_of(self.operation)
        if self.operation.purpose not in {"STARTUP", "VERIFIED_VERSION"}:
            raise RuntimeRefusedError("CURRENT_STATUS_INTENT_REFUSED")
        if (
            type(self.context_ref) is not str
            or self.context_ref != f"status/{self.provider_id.value}.json"
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_INTENT_REFUSED")
        for value in (self.context_sha256, self.observed_installation_sha256):
            if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise RuntimeRefusedError("CURRENT_STATUS_INTENT_REFUSED")
        if (
            type(self.issued_mono_ns) is not int
            or type(self.expires_mono_ns) is not int
            or not 0 <= self.issued_mono_ns < self.expires_mono_ns <= MAX_INT64
            or self.expires_mono_ns - self.issued_mono_ns > 300000 * 1_000_000
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_INTENT_REFUSED")

    @property
    def provider_id(self) -> ProviderId:
        return self.operation.provider

    @property
    def account_id(self) -> str:
        return self.operation.account_id

    @property
    def start_nonce(self) -> str:
        return self.operation.start_nonce

    @property
    def operation_id(self) -> str:
        return current_status_operation_id_of(self.operation)


class CurrentStatusOwnerPort(Protocol):
    """Local composition port; no service import or exported DATA authority."""

    @property
    def clock(self) -> Clock: ...

    @property
    def journal(self) -> BrainJournal: ...

    def check_binding(self) -> None: ...

    def poll(self) -> None: ...

    def check_intent(self, session: Session, intent: CurrentStatusIntent) -> None: ...

    def retire_intent(self, intent: CurrentStatusIntent, *, completed: bool) -> None: ...

    def check_completed(self, session: Session, intent: CurrentStatusIntent) -> None: ...

    def prune_retired(self) -> None: ...


class CharterDigestReader(Protocol):
    """The actual Core read port; SafeBox owns the current immutable digest."""

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest: ...


@dataclass(slots=True, repr=False)
class _Admitting:
    queued: _Queued
    read_task: asyncio.Task[CharterDigest | None]
    retiring: bool = False
    delivered_error: BaseException | None = None


@dataclass(slots=True, repr=False)
class _CurrentStatusExchange:
    session: Session
    intent: CurrentStatusIntent
    issued_utc_ns: int
    phase: _StatusPhase = _StatusPhase.QUEUED


@dataclass(frozen=True, slots=True, repr=False)
class _CurrentCompletedStatus:
    session: Session
    intent: CurrentStatusIntent
    report: AccountStatusReportV2


def _saved_plan_window(
    entries: tuple[JournalEntry, ...], plan: AiCallPlannedRecord
) -> OriginalCallWindowV1:
    starts = [
        e.record
        for e in entries
        if e.record_hash == plan.started_record_hash and isinstance(e.record, CycleStartedRecordV3)
    ]
    if (
        len(starts) != 1
        or starts[0].original_call_window is None
        or (starts[0].cycle_id, starts[0].pack_sha256, starts[0].pack_ref)
        != (plan.request.cycle_id, plan.request.pack_sha256, plan.request.pack_ref)
    ):
        raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_UNAVAILABLE")
    parent = starts[0].original_call_window
    window = parent
    if plan.episode_id is not None:
        opened = [
            e.record
            for e in entries
            if e.record_hash == plan.episode_opened_record_hash
            and isinstance(e.record, EpisodeOpenedRecord)
        ]
        if (
            len(opened) != 1
            or opened[0].original_call_window is None
            or (
                opened[0].started_record_hash,
                opened[0].cycle_id,
                opened[0].episode_id,
                opened[0].pack_sha256,
                opened[0].symbol,
            )
            != (
                plan.started_record_hash,
                plan.request.cycle_id,
                plan.episode_id,
                plan.request.pack_sha256,
                plan.symbol,
            )
        ):
            raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_UNAVAILABLE")
        window = opened[0].original_call_window
        if (window.issued_mono_ns, window.boot_id, window.time_namespace) != (
            parent.issued_mono_ns,
            parent.boot_id,
            parent.time_namespace,
        ) or window.expires_mono_ns > parent.expires_mono_ns:
            raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_BINDING_REFUSED")
    _original_role_cap(plan, window)
    return window


def _original_role_cap(plan: AiCallPlannedRecord, window: OriginalCallWindowV1) -> int:
    original = plan.original_deadline
    timing = assess_owned_call_timing(original, original.origin, original_window=window)
    origin = original.origin.observation
    if (
        timing.state is not CallTimingState.IN_WINDOW
        or timing.deadline_mono_ns is None
        or origin is None
        or window.issued_mono_ns != origin.monotonic_ns
        or timing.deadline_mono_ns > window.expires_mono_ns
    ):
        raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_BINDING_REFUSED")
    return timing.deadline_mono_ns


class CoreInvocationProducer:
    """Core-owned durable invocation producer over the existing native journal.

    Production composition supplies this concrete owner, not a readiness flag.
    It adds no account/retry/budget authority and cannot manufacture a candidate,
    cycle or completed call. Its journal context is not proof of transport auth.
    """

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        publisher: InvocationContextPublisher | None = None,
    ) -> None:
        if type(journal) is not BrainJournal or (
            publisher is not None and publisher.clock is not clock
        ):
            raise RuntimeRefusedError("CORE_INVOCATION_OWNER_REQUIRED")
        self.journal, self.clock = journal, clock
        self._publisher = publisher

    def _entries(self) -> tuple[JournalEntry, ...]:
        return self.journal.replay()

    @staticmethod
    def _intent(job: BrainJob) -> InvocationIntent:
        intent = job.invocation
        if type(intent) is not InvocationIntent:
            raise RuntimeRefusedError("EXPLICIT_INVOCATION_REQUIRED")
        intent.__post_init__()
        request = _request(job.request)
        if (
            request.role not in INVOCATION_ROLES[intent.kind]
            or not invocation_schema_allowed(intent.kind, request.output_schema_id)
            or (request.purpose is CallPurpose.PROBE) != intent.probe_only
        ):
            raise RuntimeRefusedError("INVOCATION_INTENT_REFUSED")
        # STATUS/VERSION are local startup probes, never budgeted canary jobs.
        # Their actual producer belongs to the runner's startup owner.
        if intent.kind in {InvocationKind.STATUS, InvocationKind.VERSION}:
            raise RuntimeRefusedError("STARTUP_PROBE_OWNER_REQUIRED")
        return intent

    def _scope(self, job: BrainJob, entries: tuple[JournalEntry, ...]) -> str | None:
        intent, request = self._intent(job), job.request
        if isinstance(request, WorkCallRequestV2):
            matches = [e for e in entries if e.record_hash == request.declaration_record_hash]
            if len(matches) != 1 or not isinstance(matches[0].record, WorkDeclaredRecordV1):
                raise RuntimeRefusedError("DURABLE_WORK_DECLARATION_REQUIRED")
            original = matches[0].record
            validate_dispatch_binding(original.graph, request.binding)
            scope = request.binding.definition.work.definition.scope
            if (
                job.provider_id is not scope.provider_id
                or (job.episode_id, job.symbol, job.round_no, job.attempt)
                != (
                    scope.episode_id,
                    scope.symbol,
                    request.binding.definition.round_no,
                    request.binding.definition.attempt,
                )
                or job.work_plan is None
                or job.work_plan.request != request
                or self.work_window_lifetime(original.operation_window) != "LIVE"
            ):
                raise RuntimeRefusedError("WORK_DECLARATION_BINDING_REFUSED")
            return matches[0].record_hash
        if type(request) is ManagementCallRequest:
            return self._management_scope(job, request, entries)
        if intent.kind in PROBE_INVOCATION_KINDS:
            if job.episode_id is not None or job.symbol is not None or job.round_no:
                raise RuntimeRefusedError("PROBE_SCOPE_REFUSED")
            return None
        if any(
            type(entry.record) is CycleAbortedRecord and entry.record.cycle_id == request.cycle_id
            for entry in entries
        ):
            raise RuntimeRefusedError("INVOCATION_SCOPE_CLOSED")
        if intent.kind is InvocationKind.FORECASTER:
            return self._cycle_scope(job, entries)
        candidates = [
            entry
            for entry in entries
            if type(entry.record) is CandidateRecord
            and entry.record.episode_id == job.episode_id
            and entry.record.verdict is GateVerdict.CANDIDATE
        ]
        if job.episode_id is None or len(candidates) != 1:
            raise RuntimeRefusedError("DURABLE_CANDIDATE_REQUIRED")
        candidate = candidates[0].record
        if type(candidate) is not CandidateRecord:
            raise RuntimeRefusedError("DURABLE_CANDIDATE_REQUIRED")
        if (
            (candidate.cycle_id, candidate.symbol, candidate.pack_ref)
            != (request.cycle_id, job.symbol, request.pack_ref)
            or (
                (job.plan is None or job.plan.coordinator_work is not None)
                and candidate.at_utc_ns > self.clock.now_utc_ns()
            )
            or any(
                isinstance(entry.record, DecisionRecord | DecisionRecordV2 | DecisionRecordV3)
                and entry.record.episode_id == job.episode_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("INVOCATION_EPISODE_REFUSED")
        return candidates[0].record_hash

    def _cycle_scope(self, job: BrainJob, entries: tuple[JournalEntry, ...]) -> str:
        request = job.request
        starts = [
            entry
            for entry in entries
            if type(entry.record)
            in {CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3}
            and getattr(entry.record, "cycle_id", None) == request.cycle_id
        ]
        if len(starts) != 1:
            raise RuntimeRefusedError("DURABLE_CYCLE_REQUIRED")
        start = starts[0].record
        if not isinstance(start, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
            raise RuntimeRefusedError("DURABLE_CYCLE_REQUIRED")
        if (
            job.episode_id is not None
            or job.symbol is not None
            or job.round_no
            or start.pack_sha256 != request.pack_sha256
            or job.provider_id not in start.providers
            or (
                (job.plan is None or job.plan.coordinator_work is not None)
                and start.at_utc_ns > self.clock.now_utc_ns()
            )
            or any(
                type(entry.record) is CycleFinishedRecord
                and entry.record.cycle_id == request.cycle_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("INVOCATION_CYCLE_REFUSED")
        return starts[0].record_hash

    def check(self, job: BrainJob) -> None:
        """Validate explicit intent and real lifecycle BEFORE the unchanged debit."""
        self._scope(job, self._entries())

    @staticmethod
    def _debit_holds(job: BrainJob, session: Session, debit: NativeAiDispatch) -> None:
        request = _request(job.request)
        expected = (
            request.request_id,
            request.cycle_id,
            job.episode_id,
            job.symbol,
            job.provider_id,
            request.account_id,
            request.model_id,
            request.role,
            request.purpose,
            job.round_no,
            job.attempt,
            request.output_schema_id,
            request.pack_sha256,
            request.pack_ref,
            canonical_sha256((request.system_text, request.user_text)),
            request.deadline_utc_ns,
        )
        actual = (
            debit.request_id,
            debit.cycle_id,
            debit.episode_id,
            debit.symbol,
            debit.provider_id,
            debit.account_id,
            debit.model_id,
            debit.role,
            debit.purpose,
            debit.round_no,
            debit.attempt,
            debit.output_schema_id,
            debit.pack_sha256,
            debit.pack_ref,
            debit.prompt_sha256,
            debit.deadline_utc_ns,
        )
        if (
            type(session) is not Session
            or session.provider_id is not job.provider_id
            or session.peer_uid != RUNNER_UID_OF[job.provider_id]
            or session.hello.provider_id is not job.provider_id
            or actual != expected
            or (debit.scope if isinstance(debit, AiDispatchRecordV2) else None)
            != (request.scope if isinstance(request, ManagementCallRequest) else None)
        ):
            raise RuntimeRefusedError("INVOCATION_DEBIT_BINDING_REFUSED")

    def _ordinary_window(
        self, job: BrainJob, debit: NativeAiDispatch, entries: tuple[JournalEntry, ...]
    ) -> OriginalCallWindowV1 | None:
        if not isinstance(debit, AiDispatchRecordV3) or debit.coordinator_call_window is not None:
            return None
        plan = job.plan
        plans = [
            e
            for e in entries
            if e.record_hash == debit.planned_record_hash
            and isinstance(e.record, AiCallPlannedRecord)
        ]
        debits = [i for i, e in enumerate(entries) if e.record == debit]
        if plan is None or len(plans) != 1 or plans[0].record != plan or len(debits) != 1:
            raise RuntimeRefusedError("DURABLE_ORDINARY_PLAN_REQUIRED")
        prefix = entries[: debits[0]]
        if plans[0] not in prefix:
            raise RuntimeRefusedError("DURABLE_ORDINARY_PLAN_REQUIRED")
        window = _saved_plan_window(prefix, plan)
        cap = _original_role_cap(plan, window)
        captured = self.capture_completion_clock()
        if captured is None:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        bracket, boot, namespace = captured
        timing = assess_owned_call_timing(
            plan.original_deadline, debit.dispatched, original_window=window
        )
        if (
            (boot, namespace) != (window.boot_id, window.time_namespace)
            or not (
                window.issued_mono_ns
                <= bracket.monotonic_before_ns
                <= bracket.monotonic_after_ns
                < cap
            )
            or timing.state is not CallTimingState.IN_WINDOW
        ):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        return OriginalCallWindowV1(
            issued_mono_ns=window.issued_mono_ns,
            expires_mono_ns=min(cap, window.expires_mono_ns),
            boot_id=window.boot_id,
            time_namespace=window.time_namespace,
        )

    def produce(
        self,
        job: BrainJob,
        session: Session,
        debit: NativeAiDispatch,
        *,
        on_publication: Callable[[NativeBrainInvocation, InvocationPublication | None], None]
        | None = None,
    ) -> NativeBrainInvocation:
        """Fsync context after its debit; an uncertain delivery never mints a second id."""
        self._debit_holds(job, session, debit)
        entries = self._entries()
        scope = self._scope(job, entries)
        matches = [
            entry
            for entry in entries
            if type(entry.record)
            in {AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4}
            and entry.record == debit
        ]
        if len(matches) != 1 or any(
            isinstance(
                entry.record, (AiInvocationRecord, AiInvocationRecordV3, AiInvocationRecordV4)
            )
            and entry.record.request_id == debit.request_id
            for entry in entries
        ):
            raise RuntimeRefusedError("DURABLE_INVOCATION_DEBIT_REQUIRED")
        intent = self._intent(job)
        request = _request(job.request)
        digest, debit_hash = request_sha256(request), matches[0].record_hash
        schema = (
            canary_schema_bytes()
            if intent.kind is InvocationKind.PROBE
            else schema_bytes(request.output_schema_id)
        )
        common = {
            "provider_id": job.provider_id,
            "runner_uid": session.peer_uid,
            "start_nonce": session.hello.start_nonce,
            "call_id": invocation_id_of(debit_hash, digest, intent.kind),
            "episode_id": job.episode_id,
            "kind": intent.kind,
            "probe_only": intent.probe_only,
            "request_sha256": digest,
            "dispatch_record_hash": debit_hash,
            "scope_record_hash": scope,
            "issued_utc_ns": self.clock.now_utc_ns(),
            "deadline_utc_ns": request.deadline_utc_ns,
            "output_schema_id": request.output_schema_id,
            "schema_sha256": canonical_sha256(loads_strict(schema)),
        }
        frame: NativeBrainInvocation
        if request.purpose is CallPurpose.DECISION:
            context = InvocationMetadataV2.model_validate(
                {
                    **common,
                    "v": 2,
                    "expected_charter_sha256": debit.charter_sha256,
                    "original_call_window": self._ordinary_window(job, debit, entries),
                    **(
                        {"work_declared_record_hash": request.declaration_record_hash}
                        if isinstance(request, WorkCallRequestV2)
                        else {}
                    ),
                    **(
                        {
                            "coordinator_declared_record_hash": (
                                job.plan.coordinator_work.declaration_record_hash
                            )
                        }
                        if job.plan is not None and job.plan.coordinator_work is not None
                        else {}
                    ),
                },
                strict=True,
            )
            if isinstance(request, WorkCallRequestV2):
                if not isinstance(debit, AiDispatchRecordV4):
                    raise RuntimeRefusedError("WORK_DISPATCH_REQUIRED")
                frame = WorkInvocationV2(
                    context=context,
                    request=request,
                    call_window=debit.call_window,
                    output_schema_json=schema.decode("ascii"),
                )
                invocation = self.journal.append(
                    AiInvocationRecordV4(
                        at_utc_ns=context.issued_utc_ns,
                        request_id=request.request_id,
                        context=context,
                        declaration_record_hash=debit.declaration_record_hash,
                        planned_record_hash=debit.planned_record_hash,
                        call_window=debit.call_window,
                        call_payload_sha256=sha256(raw_call_bytes(frame)).hexdigest(),
                    )
                )
            else:
                frame = BrainInvocationV2(
                    context=context, request=request, output_schema_json=schema.decode("ascii")
                )
                invocation = self.journal.append(
                    AiInvocationRecordV3(
                        at_utc_ns=context.issued_utc_ns,
                        request_id=request.request_id,
                        context=context,
                        coordinator_call_window=(
                            debit.coordinator_call_window
                            if isinstance(debit, AiDispatchRecordV3)
                            else None
                        ),
                        call_payload_sha256=(
                            sha256(raw_call_bytes(frame)).hexdigest()
                            if (
                                isinstance(request, ManagementCallRequest)
                                and job.management is not None
                                and job.management.operation_horizon is not None
                            )
                            or (
                                isinstance(debit, AiDispatchRecordV3)
                                and debit.coordinator_call_window is None
                                and job.plan is not None
                            )
                            else None
                        ),
                    )
                )
        else:
            legacy_context = InvocationMetadataV1.model_validate({**common, "v": 1}, strict=True)
            frame = BrainInvocationV1(
                context=legacy_context, request=request, output_schema_json=schema.decode("ascii")
            )
            invocation = self.journal.append(
                AiInvocationRecord(
                    at_utc_ns=legacy_context.issued_utc_ns,
                    request_id=request.request_id,
                    context=legacy_context,
                )
            )
        publication = (
            self._publisher.publish_invocation(frame, matches[0], invocation)
            if self._publisher is not None
            else None
        )
        if on_publication is not None:
            on_publication(frame, publication)
        return frame

    def _management_scope(
        self, job: BrainJob, request: ManagementCallRequest, entries: tuple[JournalEntry, ...]
    ) -> str:
        if job.attempt != 0:
            raise RuntimeRefusedError("MANAGEMENT_REPAIR_UNAVAILABLE")
        if (
            type(job.management) is not PreparedManagementContext
            or job.management.request != request
            or job.episode_id != request.scope.episode_id
            or job.symbol is not None
            or job.round_no != 0
            or job.pack is not None
        ):
            raise RuntimeRefusedError("MANAGEMENT_SCOPE_REFUSED")
        scopes = [
            entry
            for entry in entries
            if isinstance(entry.record, ManagementReviewRecord)
            and entry.record.request_id == request.request_id
        ]
        if len(scopes) != 1:
            raise RuntimeRefusedError("DURABLE_MANAGEMENT_REQUEST_REQUIRED")
        original = scopes[0].record
        if not isinstance(original, ManagementReviewRecord) or (
            original.scope != request.scope
            or original.request_sha256 != request_sha256(request)
            or original.provider_id is not job.provider_id
            or original.account_id != request.account_id
            or original.model_id != request.model_id
            or original.attempt != job.attempt
            or (
                original.operation_horizon
                if isinstance(original, ManagementReviewRecordV2)
                else None
            )
            != job.management.operation_horizon
            or original.at_utc_ns > self.clock.now_utc_ns()
            or any(
                isinstance(entry.record, (AiCallRecordV2, AiCallRecordV4))
                and entry.record.request_id == request.request_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("MANAGEMENT_REQUEST_BINDING_REFUSED")
        return scopes[0].record_hash

    def check_management_horizon(self, horizon: ManagementOperationHorizonV1) -> int:
        """Ask the existing publisher's actual clock/domain owner; never issue a new cap."""
        checker = getattr(self._publisher, "check_management_horizon", None)
        if not callable(checker):
            raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED")
        try:
            remaining = checker(horizon)
        except (OSError, RuntimeError, ValueError):
            raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED") from None
        if type(remaining) is not int or remaining <= 0:
            raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED")
        return remaining

    def management_slot_lifetime(
        self, horizon: ManagementOperationHorizonV1, publication: InvocationPublication | None
    ) -> SlotLifetime:
        """Read current original-domain lifetime; a generic refusal proves no expiry."""
        reader = getattr(self._publisher, "management_slot_lifetime", None)
        if not callable(reader):
            return "UNKNOWN"
        try:
            state = reader(horizon, publication)
        except (OSError, RuntimeError, ValueError):
            return "UNKNOWN"
        return cast("SlotLifetime", state) if state in {"LIVE", "EXPIRED", "UNKNOWN"} else "UNKNOWN"

    def capture_completion_clock(self) -> tuple[ClockBracketRead, str, str] | None:
        reader = getattr(self._publisher, "capture_completion_clock", None)
        if not callable(reader):
            return None
        return cast("tuple[ClockBracketRead, str, str] | None", reader())

    def capture_original_call_window(
        self,
        factory: Callable[[], OriginalDeadlineV1],
        *,
        observe: Callable[[], ExchangeTimingV1],
    ) -> tuple[OriginalDeadlineV1, OriginalCallWindowV1]:
        """Delegate fresh capture to the existing publisher's clock and identity owner."""
        reader = getattr(self._publisher, "capture_original_call_window", None)
        if not callable(reader):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_OWNER_REQUIRED")
        return cast(
            "tuple[OriginalDeadlineV1, OriginalCallWindowV1]", reader(factory, observe=observe)
        )

    def capture_work_operation_window(self, deadline_utc_ns: int) -> OriginalCallWindowV1:
        reader = getattr(self._publisher, "capture_work_operation_window", None)
        if not callable(reader):
            raise RuntimeRefusedError("WORK_CLOCK_OWNER_REQUIRED")
        value = reader(deadline_utc_ns)
        if not isinstance(value, OriginalCallWindowV1):
            raise RuntimeRefusedError("WORK_CLOCK_OWNER_REQUIRED")
        return OriginalCallWindowV1.model_validate(value.model_dump(mode="python"), strict=True)

    def capture_work_call_window(self, operation: OriginalCallWindowV1) -> OriginalCallWindowV1:
        reader = getattr(self._publisher, "capture_work_call_window", None)
        if not callable(reader):
            raise RuntimeRefusedError("WORK_CLOCK_OWNER_REQUIRED")
        value = reader(operation)
        if not isinstance(value, OriginalCallWindowV1):
            raise RuntimeRefusedError("WORK_CLOCK_OWNER_REQUIRED")
        return OriginalCallWindowV1.model_validate(value.model_dump(mode="python"), strict=True)

    def work_window_lifetime(self, window: OriginalCallWindowV1) -> SlotLifetime:
        captured = self.capture_completion_clock()
        if captured is None:
            return "UNKNOWN"
        bracket, boot, namespace = captured
        if (boot, namespace) != (window.boot_id, window.time_namespace):
            return "UNKNOWN"
        if bracket.monotonic_before_ns < window.issued_mono_ns:
            return "UNKNOWN"
        if bracket.monotonic_before_ns >= window.expires_mono_ns:
            return "EXPIRED"
        return "LIVE" if bracket.monotonic_after_ns < window.expires_mono_ns else "UNKNOWN"

    async def read_original_call_export(
        self, original: JournalEntry, dispatched: JournalEntry, invoked: JournalEntry
    ) -> InvocationPublication | None:
        reader = getattr(self._publisher, "read_original_call_export", None)
        if not callable(reader):
            return None
        # One fixed-size read on the shared executor, with no Runtime/journal mutation there.
        return cast(
            "InvocationPublication | None",
            await asyncio.to_thread(reader, original, dispatched, invoked),
        )


class AccountOperationRetirement(Protocol):
    """Risk-reducing retirement only; this port grants no operation or result authority."""

    def retire_provider(self, provider: ProviderId) -> None: ...

    def observe_runner_report(self, session: Session, report: AccountOperationReportV1) -> None: ...


class BrainRuntime:
    def __init__(  # noqa: PLR0913 -- One optional composition port preserves constructor callers as explicit HOLD.
        self,
        journal: BrainJournal,
        clock: Clock,
        settings: BrainSettings,
        specs: Mapping[ProviderId, ProviderSpec],
        models: Mapping[tuple[ProviderId, str], str],
        *,
        prompt_guard: Callable[[str], bool],
        charter_hash: Callable[[], str] | None,
        output_guard: Callable[[str], bool] | None = None,
    ) -> None:
        if (
            type(journal) is not BrainJournal
            or type(settings) is not BrainSettings
            or (output_guard is not None and not callable(cast("object", output_guard)))
            or not callable(prompt_guard)
        ):
            raise RuntimeRefusedError("CORE_OWNER_REQUIRED")
        self.journal, self.clock, self.settings = journal, clock, settings
        self._invocations: CoreInvocationProducer | None = None
        self.book = ProviderBook(journal)
        self.budget = CallBudget(
            journal,
            clock,
            settings,
            management_slot=self._management_slot_lifetime,
            clock_observation=self.capture_clock_observation,
            ordinary_clock=self._ordinary_budget_clock,
        )
        self._specs, self._models = dict(specs), dict(models)
        self._prompt_guard, self._charter = prompt_guard, charter_hash
        self._output_guard = output_guard
        self._timing_observer: Callable[[], OwnedExchangeObservation] | None = None
        self._charter_reader: CharterDigestReader | None = None
        self._admitting: _Admitting | None = None
        self._admission_failure: BaseException | None = None
        self._closing_task: asyncio.Task[None] | None = None
        self._sessions: dict[ProviderId, Session] = {}
        self._reports: dict[ProviderId, ProviderStatusReport] = {}
        self._canaries: set[tuple[ProviderId, str, str]] = set()
        self._queue: list[tuple[int, int, str, _Queued]] = []
        self._queued: set[str] = set()
        self._order_decision_consumer: Callable[[AiCallRecord], None] | None = None
        self._decision_consumer: Callable[[JournalEntry], None] | None = None
        self._paper_origin_reader: Callable[[], FinalDecisionOrigin | None] | None = None
        self._management_result_event: asyncio.Event | None = None
        self._pending: dict[str, _Pending] = {}
        self._outbox: deque[tuple[Session, LinkFrame]] = deque()
        self._signins: dict[str, _SignIn] = {}
        self._wake = asyncio.Event()
        self._canary_event: asyncio.Event | None = None
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        self._account_operation_retirement: AccountOperationRetirement | None = None
        self._broken = False
        self._login_contexts: LoginContextRetirer | None = None
        self._login_context_failed = False
        self._status_contexts: StatusContextOwner | None = None
        self._status_pending: dict[str, tuple[Session, StatusIntent]] = {}
        self._status_context_failed = False
        self._status_exchanges: dict[str, _StatusExchange] = {}
        self._status_completed: dict[
            tuple[ProviderId, str], _CompletedStatus | _CurrentCompletedStatus
        ] = {}
        self._current_status_owner: CurrentStatusOwnerPort | None = None
        self._current_status_exchanges: dict[str, _CurrentStatusExchange] = {}
        self._current_status_pending: dict[str, tuple[Session, CurrentStatusIntent]] = {}
        self._installation_owner: InstallationAdmissionOwner | None = None
        self._installation_holds: set[ProviderId] = set()
        self._installation_waiting: set[ProviderId] = set()
        self._sending: dict[ProviderId, int] = {}
        # A transport delivery attempt is conservative activity, not helper-start proof.
        self._signin_delivery: set[str] = set()

    def _bind_installation(self, owner: InstallationAdmissionOwner) -> None:
        if (
            owner.clock is not self.clock
            or self._installation_owner is not None
            or self._task is not None
            or self._sessions
            or self._queue
            or self._pending
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        self._installation_owner = owner
        self._installation_holds.update(self._specs)

    def _installation_owned(self, owner: InstallationAdmissionOwner) -> None:
        if (
            self._installation_owner is None
            or owner is not self._installation_owner
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")

    def _installation_hold(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> None:
        self._installation_owned(owner)
        if not providers <= self._specs.keys():
            raise RuntimeRefusedError("CORE_INSTALLATION_PROVIDER_REFUSED")
        changed = bool(providers - self._installation_holds)
        self._installation_holds.update(providers)
        # A prior IO failure may have latched the hold without retiring its native
        # permit. Every repeated hold retries the risk-reducing operation.
        if self._account_operation_retirement is not None:
            for provider in providers:
                self._account_operation_retirement.retire_provider(provider)
        for provider in providers:
            self.revoke_current_statuses(provider)
        if changed:
            self._wake.set()

    def _installation_stage(
        self, owner: InstallationAdmissionOwner, specs: Mapping[ProviderId, ProviderSpec]
    ) -> frozenset[ProviderId]:
        self._installation_owned(owner)
        if set(specs) != set(self._specs):
            raise RuntimeRefusedError("CORE_INSTALLATION_CATALOG_REFUSED")
        for provider, spec in specs.items():
            if (
                type(provider) is not ProviderId
                or type(spec) is not ProviderSpec
                or replace(self._specs[provider], tree_sha256=spec.tree_sha256) != spec
                or (
                    spec.tree_sha256 is not None
                    and (
                        type(spec.tree_sha256) is not str
                        or len(spec.tree_sha256) != _TREE_SHA256_LENGTH
                        or any(char not in "0123456789abcdef" for char in spec.tree_sha256)
                    )
                )
            ):
                raise RuntimeRefusedError("CORE_INSTALLATION_CATALOG_REFUSED")
        changed = frozenset(
            provider for provider in specs if specs[provider] != self._specs[provider]
        )
        missing = frozenset(
            provider for provider, spec in specs.items() if spec.tree_sha256 is None
        )
        self._installation_hold(owner, changed | missing)
        return changed

    def _installation_resume(
        self,
        owner: InstallationAdmissionOwner,
        specs: Mapping[ProviderId, ProviderSpec],
        providers: frozenset[ProviderId],
    ) -> None:
        changed = self._installation_stage(owner, specs)
        if (
            not providers <= specs.keys()
            or providers & changed
            or any(specs[provider].tree_sha256 is None for provider in providers)
        ):
            raise InstallationHeldError
        resumed = self._installation_holds & providers
        self._installation_holds.difference_update(providers)
        if resumed:
            self._wake.set()

    def _installation_relay_busy(self, session: Session, frame: LinkFrame) -> bool:
        if (
            session.provider_id not in self._installation_holds
            or frame.verb is not LinkVerb.SIGNIN_START
            or type(frame.body) is not SignInStart
        ):
            return True
        view = self._signins.get(frame.body.session_id)
        # Only the exact never-delivered START may be revoked by actual detach.
        return not (
            view is not None
            and view.runner is session
            and view.account_id == frame.body.account_id
            and view.state is SignInState.STARTING
            and view.session_id not in self._signin_delivery
        )

    def _installation_quiescent(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> bool:
        self._installation_owned(owner)
        return not (
            any(row.session.provider_id in providers for row in self._pending.values())
            or any(self._sending.get(provider, 0) for provider in providers)
            or any(row.session.provider_id in providers for row in self._status_rows())
            or any(
                session.provider_id in providers and self._installation_relay_busy(session, frame)
                for session, frame in self._outbox
            )
            or any(
                view.provider_id in providers
                and view.session_id in self._signin_delivery
                and view.state not in SIGNIN_FINAL_STATES | {SignInState.VERIFYING}
                for view in self._signins.values()
            )
        )

    def _installation_sessions(
        self, owner: InstallationAdmissionOwner, providers: frozenset[ProviderId]
    ) -> tuple[Session, ...]:
        self._installation_owned(owner)
        return tuple(
            session for provider, session in self._sessions.items() if provider in providers
        )

    def _installation_commit(
        self,
        owner: InstallationAdmissionOwner,
        specs: Mapping[ProviderId, ProviderSpec],
        providers: frozenset[ProviderId],
    ) -> None:
        self._installation_stage(owner, specs)
        if not self._installation_quiescent(owner, providers) or any(
            provider in self._sessions for provider in providers
        ):
            raise InstallationHeldError
        for provider in providers:
            self._specs[provider] = specs[provider]
            # Native commit stays held until the SAME owner fsyncs ACCEPTED.
            self._installation_holds.add(provider)
            self._installation_waiting.add(provider)
        self._wake.set()

    def _installation_check(self, provider: ProviderId) -> None:
        if self._installation_owner is not None:
            self._installation_owner.check(provider)
            if provider in self._installation_holds:
                raise InstallationHeldError

    async def _send(self, session: Session, frame: LinkFrame) -> None:
        provider = session.provider_id
        self._sending[provider] = self._sending.get(provider, 0) + 1
        try:
            await session.channel.send(frame)
        finally:
            remaining = self._sending[provider] - 1
            if remaining:
                self._sending[provider] = remaining
            else:
                del self._sending[provider]
            self._wake.set()

    def bind_login_contexts(self, owner: LoginContextRetirer) -> None:
        """Bind before startup; publication remains the actual admin owner's effect."""
        if (
            owner.clock is not self.clock
            or self._login_contexts is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_LOGIN_CONTEXT_OWNER_REQUIRED")
        self._login_contexts = owner

    def check_context_retirement(self) -> None:
        """Admin checks AFTER its cleanup effect and BEFORE acknowledging success."""
        if self._login_context_failed:
            raise RuntimeRefusedError("LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED")
        if self._status_context_failed:
            raise RuntimeRefusedError("STATUS_CONTEXT_RETIREMENT_UNCONFIRMED")

    def bind_status_contexts(self, owner: StatusContextOwner) -> None:
        """Bind one genuine same-journal/Clock owner before any native session."""
        if (
            owner.clock is not self.clock
            or owner.journal is not self.journal
            or self._status_contexts is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
        self._status_contexts = owner

    def _status_busy(self, provider: ProviderId) -> bool:
        return any(row.session.provider_id is provider for row in self._status_rows())

    def _status_active_count(self) -> int:
        return sum(
            row.phase not in {_StatusPhase.QUEUED, _StatusPhase.REPORTED}
            for row in self._status_rows()
        )

    def _status_capacity(self, provider: ProviderId) -> bool:
        return not any(
            row.session.provider_id is provider for row in self._pending.values()
        ) and len(self._pending) + self._status_active_count() < min(
            _STATUS_HOST_CAP, self.settings.max_concurrent_calls
        )

    def _drop_status_receipts(self, provider: ProviderId, account: str | None = None) -> None:
        self._status_completed = {
            key: row
            for key, row in self._status_completed.items()
            if key[0] is not provider or (account is not None and key[1] != account)
        }
        self._prune_current_status_proofs()

    @staticmethod
    def _positive_status(report: AccountStatusReportV1 | AccountStatusReportV2) -> bool:
        return (
            report.installed is True
            and report.version_ok is True
            and report.signed_in is True
            and report.reason is None
            and report.auth_method is not None
            and (report.provider_id is not ProviderId.CODEX_CLI or report.auth_method == "chatgpt")
        )

    def _completed_status(
        self, session: Session, account: str
    ) -> AccountStatusReportV1 | AccountStatusReportV2:
        if self._status_busy(session.provider_id):
            raise RuntimeRefusedError("STATUS_OPERATION_IN_PROGRESS")
        row = self._status_completed.get((session.provider_id, account))
        if (
            row is None
            or row.session is not session
            or self._sessions.get(session.provider_id) is not session
        ):
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        if type(row) is _CurrentCompletedStatus:
            return self._completed_current_status(session, account, row)
        if type(row) is not _CompletedStatus:
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        native = AccountStatusReportV1.model_validate(row.report.__dict__, strict=True)
        spec = self._specs.get(session.provider_id)
        record = AccountBook.of(self.journal).account(session.provider_id, account)
        if (
            row.intent.start_nonce != session.hello.start_nonce
            or (
                native.provider_id,
                native.account_id,
                native.session_id,
                native.operation_id,
                native.context_sha256,
            )
            != (
                session.provider_id,
                account,
                row.intent.session_id,
                row.intent.operation_id,
                row.intent.context_sha256,
            )
            or (native.cli_version, native.tree_sha256)
            != (session.hello.cli_version, session.hello.tree_sha256)
            or spec is None
            or (spec.version_pin, spec.tree_sha256) != (native.cli_version, native.tree_sha256)
            or record is None
            or record.removed_utc_ns is not None
            or not self._positive_status(native)
        ):
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        return native

    def _mark_status_unknown(self, row: _StatusExchange) -> None:
        row.phase = _StatusPhase.UNKNOWN
        self._drop_status_receipts(row.session.provider_id)
        self._set_state(
            row.session.provider_id, row.intent.account_id, ProviderBookState.UNAVAILABLE
        )

    def _cancel_status_exchange(self, session_id: str) -> None:
        row = self._status_exchanges.get(session_id)
        if row is None:
            return
        self._drop_status_receipts(row.session.provider_id, row.intent.account_id)
        if row.phase is _StatusPhase.REPORTED or (
            row.phase is _StatusPhase.QUEUED and self._status_still_queued(row)
        ):
            # Only an item never popped for send, or a genuinely received clean
            # report, establishes that no STATUS cleanup ACK remains to obtain.
            del self._status_exchanges[session_id]
            self._outbox = deque(
                (session, frame)
                for session, frame in self._outbox
                if not (
                    session is row.session
                    and frame.verb is LinkVerb.ACCOUNT_CHECK
                    and getattr(frame.body, "session_id", None) == session_id
                )
            )
        elif row.phase is not _StatusPhase.UNKNOWN:
            row.phase = _StatusPhase.CANCELLING
            if not row.cancel_sent and self._sessions.get(row.session.provider_id) is row.session:
                self._relay(
                    row.session,
                    LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=session_id)),
                )
        self._wake.set()

    def _status_still_queued(self, row: _StatusExchange) -> bool:
        return any(
            session is row.session
            and frame.verb is LinkVerb.ACCOUNT_CHECK
            and type(frame.body) is AccountStatusCheckV1
            and (
                frame.body.account_id,
                frame.body.session_id,
                frame.body.operation_id,
                frame.body.context_sha256,
            )
            == (
                row.intent.account_id,
                row.intent.session_id,
                row.intent.operation_id,
                row.intent.context_sha256,
            )
            for session, frame in self._outbox
        )

    def _finish_status_cleanup(self, row: _StatusExchange) -> None:
        sid = row.intent.session_id
        pending = self._status_pending.get(sid)
        if (
            self._status_exchanges.get(sid) is not row
            or pending is None
            or pending[0] is not row.session
            or pending[1] is not row.intent
        ):
            raise RuntimeRefusedError("STATUS_CLEANUP_ACK_REFUSED")
        # Actual correlated cleanup releases physical debt. Exact permit removal
        # has its own immutable-file/fsync guards and retains genuine IO debt.
        del self._status_exchanges[sid]
        self._retire_status_permit(sid)
        self._outbox = deque(
            (session, frame)
            for session, frame in self._outbox
            if not (
                session is row.session
                and frame.verb is LinkVerb.SIGNIN_CANCEL
                and getattr(frame.body, "session_id", None) == sid
            )
        )
        self._wake.set()

    def _status_cancelled_ack(self, session: Session, event: SignInEvent) -> bool:
        row = self._status_exchanges.get(event.session_id)
        if row is None or row.phase is not _StatusPhase.CANCELLING:
            return False
        if (
            row.session is not session
            or not row.cancel_sent
            or self._sessions.get(session.provider_id) is not session
            or row.intent.start_nonce != session.hello.start_nonce
            or (event.provider_id, event.account_id) != (session.provider_id, row.intent.account_id)
            or event.state is not SignInState.CANCELLED
            or event.reason != BrainReason.CANCELLED.value
            or event.url is not None
            or event.user_code is not None
            or event.needs_paste
            or event.expires_utc_ns is not None
        ):
            raise RuntimeRefusedError("STATUS_CLEANUP_ACK_REFUSED")
        # This is only native current-runner correlation. The future Runner must
        # emit this ACK after actual Root terminal+EOF/pipe cleanup, not a bool.
        self._finish_status_cleanup(row)
        return True

    def account_status(self, session: Session, report: AccountStatusReportV1) -> None:
        if (
            self._sessions.get(session.provider_id) is not session
            or type(report) is not AccountStatusReportV1
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        if report.model_extra:
            raise RuntimeRefusedError("STATUS_REPORT_REFUSED")
        native = AccountStatusReportV1.model_validate(report.__dict__, strict=True)
        row = self._status_exchanges.get(native.session_id)
        if (
            row is None
            or row.session is not session
            or row.phase not in {_StatusPhase.SENDING, _StatusPhase.SENT, _StatusPhase.CANCELLING}
            or row.report is not None
            or row.intent.start_nonce != session.hello.start_nonce
            or (native.provider_id, native.account_id, native.operation_id, native.context_sha256)
            != (
                session.provider_id,
                row.intent.account_id,
                row.intent.operation_id,
                row.intent.context_sha256,
            )
            or (native.cli_version, native.tree_sha256)
            != (session.hello.cli_version, session.hello.tree_sha256)
            or not row.issued_utc_ns <= native.observed_utc_ns <= self.clock.now_utc_ns()
        ):
            raise RuntimeRefusedError("STATUS_REPORT_REFUSED")
        if row.phase is _StatusPhase.CANCELLING:
            # Contract511: this exact current report follows real Root terminal,
            # EOF and pipe cleanup. Cancellation already revoked admission; a
            # late result can retire debt only, never be stored or become DONE_OK.
            self._finish_status_cleanup(row)
            return
        if self.pending_status(session, native.session_id) is not row.intent:
            raise RuntimeRefusedError("STATUS_REPORT_REFUSED")
        row.report, row.phase = native, _StatusPhase.REPORTED
        self._wake.set()

    def _status_completion(self, view: _SignIn) -> _CompletedStatus:
        intent = self.pending_status(view.runner, view.session_id)
        row = self._status_exchanges.get(view.session_id)
        if (
            intent is None
            or row is None
            or row.session is not view.runner
            or row.intent is not intent
            or row.phase is not _StatusPhase.REPORTED
            or row.report is None
            or not self._positive_status(row.report)
        ):
            raise RuntimeRefusedError("STATUS_COMPLETION_UNAVAILABLE")
        return _CompletedStatus(view.runner, intent, row.report)

    def _expire_statuses(self) -> None:
        now = self.clock.monotonic_ns()
        for operation_id, current in tuple(self._current_status_exchanges.items()):
            if (
                current.phase not in {_StatusPhase.CANCELLING, _StatusPhase.UNKNOWN}
                and now >= current.intent.expires_mono_ns
            ):
                self._revoke_current_status(operation_id)
        for sid, row in tuple(self._status_exchanges.items()):
            if (
                row.phase in {_StatusPhase.CANCELLING, _StatusPhase.UNKNOWN}
                or now < row.intent.expires_mono_ns
            ):
                continue
            view = self._signins.get(sid)
            if view is not None and view.runner is row.session:
                self._finish_signin(view, SignInState.EXPIRED)
                self._relay(
                    row.session, LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=sid))
                )

    async def _flush_status(self, session: Session, frame: LinkFrame) -> None:
        if type(frame.body) is AccountStatusCheckV2:
            await self._flush_current_status(session, frame)
            return
        if type(frame.body) is not AccountStatusCheckV1:
            raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
        row = self._status_exchanges.get(frame.body.session_id)
        if row is None or row.session is not session or row.phase is not _StatusPhase.QUEUED:
            return
        # Popped/possibly sending is never rolled back to proven-unsent state.
        row.phase = _StatusPhase.SENDING
        try:
            if self.pending_status(session, row.intent.session_id) is not row.intent:
                raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
            await self._send(session, frame)
        except (OSError, RuntimeError, TimeoutError):
            view = self._signins.get(row.intent.session_id)
            if (
                view is not None
                and view.runner is session
                and view.state not in SIGNIN_FINAL_STATES
            ):
                self._finish_signin(view, SignInState.FAILED)
            elif row.report is None:
                self._mark_status_unknown(row)
            else:
                self._drop_status_receipts(session.provider_id, row.intent.account_id)
        else:
            if row.phase is _StatusPhase.SENDING:
                row.phase = _StatusPhase.SENT

    async def _close_statuses(self) -> None:
        for sid, row in tuple(self._status_exchanges.items()):
            if row.phase is _StatusPhase.CANCELLING and not row.cancel_sent:
                row.cancel_sent = True
                # No cleanup claim on failure: the exact row remains unknown below.
                with suppress(OSError, RuntimeError, TimeoutError):
                    await self._send(
                        row.session, LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=sid))
                    )
        for row in self._status_exchanges.values():
            self._mark_status_unknown(row)

    def _retire_status(self, session_id: str) -> None:
        if session_id not in self._status_pending:
            return
        self._cancel_status_exchange(session_id)
        if session_id in self._status_exchanges:
            # Keep this exact one-shot permit for an already dispatched/unknown
            # operation's Root post-fence. Its original expiry is never renewed.
            # The final sign-in/cancel phase and busy exchange deny all admission.
            return
        self._retire_status_permit(session_id)

    def _retire_status_permit(self, session_id: str) -> None:
        pending = self._status_pending.get(session_id)
        if pending is None:
            return
        _session, intent = pending
        owner = self._status_contexts
        try:
            if owner is None:
                raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
            owner.retire_status(
                intent.provider_id, intent.session_id, intent.operation_id, intent.context_sha256
            )
        except (OSError, RuntimeError, ValueError):
            # Keep the exact binding on uncertainty; LOGIN cleanup must still run.
            self._status_context_failed = True
            self._broken = True
        else:
            self._status_pending.pop(session_id, None)

    def _status_current(self, view: _SignIn) -> None:
        if (
            self._closed
            or not self.available
            or self._sessions.get(view.provider_id) is not view.runner
            or self._signins.get(view.session_id) is not view
            or view.state is not SignInState.VERIFYING
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")

    def _begin_status(self, view: _SignIn) -> None:
        owner = self._status_contexts
        if owner is None:
            return  # No publisher means no executable STATUS check can be queued.
        self._status_current(view)
        self._installation_check(view.provider_id)
        if view.status_intent is not None:
            self.pending_status(view.runner, view.session_id)
            return
        try:
            intent = owner.publish_post_signin_status(
                view.runner, view.session_id, deadline_utc_ns=view.expires_utc_ns
            )
        except StatusContextIOError:
            self._status_context_failed = True
            self._broken = True
            raise
        except OSError:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError from None
        if type(intent) is not StatusIntent:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError
        try:
            intent.__post_init__()
        except RuntimeRefusedError:
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError from None
        if (
            intent.provider_id is not view.provider_id
            or intent.account_id != view.account_id
            or intent.session_id != view.session_id
            or intent.start_nonce != view.runner.hello.start_nonce
        ):
            self._status_context_failed = True
            self._broken = True
            raise StatusContextIOError
        # Retain the actual issued facts even after expiry/retirement. A repeated
        # VERIFYING must not mint a second window for this same sign-in.
        view.status_intent = intent
        self._status_pending[view.session_id] = (view.runner, intent)
        try:
            self._status_current(view)
            self._installation_check(view.provider_id)
            owner.check_status(intent)
            self._status_current(view)
            self._installation_check(view.provider_id)
        except (OSError, RuntimeError, ValueError):
            self._retire_status(view.session_id)
            self.check_context_retirement()
            raise
        self._status_exchanges[view.session_id] = _StatusExchange(
            view.runner, intent, self.clock.now_utc_ns()
        )
        self._relay(
            view.runner,
            LinkFrame(
                LinkVerb.ACCOUNT_CHECK,
                AccountStatusCheckV1(
                    operation_version=1,
                    account_id=intent.account_id,
                    session_id=intent.session_id,
                    operation_id=intent.operation_id,
                    context_sha256=intent.context_sha256,
                ),
            ),
        )

    def pending_status(self, session: Session, core_signin_session_id: str) -> StatusIntent | None:
        """Expose current protected intent; never delivery or cleanup proof."""
        view = self._signins.get(core_signin_session_id)
        if view is None or view.runner is not session:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        self._status_current(view)
        self._installation_check(view.provider_id)
        pending = self._status_pending.get(core_signin_session_id)
        if pending is None:
            return None
        current, intent = pending
        if current is not session or view.status_intent is not intent:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        now = self.clock.monotonic_ns()
        if type(now) is not int or not intent.issued_mono_ns <= now < intent.expires_mono_ns:
            self._retire_status(core_signin_session_id)
            self.check_context_retirement()
            raise RuntimeRefusedError("STATUS_CONTEXT_EXPIRED")
        owner = self._status_contexts
        if owner is None:
            raise RuntimeRefusedError("CORE_STATUS_CONTEXT_OWNER_REQUIRED")
        owner.check_status(intent)
        self._status_current(view)
        self._installation_check(view.provider_id)
        if self._status_pending.get(core_signin_session_id) is not pending:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        return intent

    def _retire_login_context(self, provider: ProviderId, session_id: str) -> None:
        if self._login_contexts is not None:
            try:
                self._login_contexts.retire_login(provider, session_id)
            except (OSError, RuntimeError, ValueError):
                # Keep cancellation/real detach/close moving; never admit another call.
                self._login_context_failed = True
                self._broken = True

    def _retire_signin(self, view: _SignIn) -> None:
        self._signin_delivery.discard(view.session_id)
        self._retire_status(view.session_id)
        self._retire_login_context(view.provider_id, view.session_id)

    def retire_unstarted_signin(self, provider: ProviderId, session_id: str) -> None:
        """Core Admin compensation after its actual bound publisher returned.

        This retires no runner operation. The publisher checks the exact native
        provider/SID document; foreign metadata remains intact and latches debt.
        Runtime-owned SID cleanup must use its existing actual lifecycle.
        """
        if (
            session_id in self._signins
            or session_id in self._signin_delivery
            or any(
                getattr(frame.body, "session_id", None) == session_id for _, frame in self._outbox
            )
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        if self._login_contexts is None:
            raise RuntimeRefusedError("CORE_LOGIN_CONTEXT_OWNER_REQUIRED")
        self._retire_login_context(provider, session_id)
        self.check_context_retirement()

    def bind_invocations(self, producer: CoreInvocationProducer) -> None:
        """One concrete production owner, before any session, queue or runtime starts."""
        if (
            type(producer) is not CoreInvocationProducer
            or producer.journal is not self.journal
            or producer.clock is not self.clock
            or self._invocations is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CORE_INVOCATION_OWNER_REQUIRED")
        self._invocations = producer

    @property
    def available(self) -> bool:
        return not self._closed and not self._broken and not self.journal.broken

    def forecast_routes(self) -> tuple[ForecastRoute, ...]:
        """Current candidates from this owner, never a caller-provided READY flag.

        These are not admission receipts. The original submit/prepare/budget path
        rechecks session/account/model/charter/canary before its durable debit.
        Unknown plan staysNone and is never used to seat FINAL here.
        """
        if not self.available or (self._charter is None and self._charter_reader is None):
            return ()
        self.book.rebuild()
        routes: dict[ProviderId, ForecastRoute] = {}
        for provider in sorted(self.settings.enabled, key=lambda p: p.value):
            try:
                self._installation_check(provider)
            except InstallationHeldError:
                continue
            session = self._sessions.get(provider)
            current = AccountBook.of(self.journal).current(provider, self.clock.now_utc_ns())
            model, spec = self._models.get((provider, "forecaster")), self._specs.get(provider)
            if session is None or current is None or model is None or spec is None:
                continue
            try:
                native = self._completed_status(session, current.account_id)
            except (RuntimeRefusedError, ValueError):
                continue
            if (
                not native.installed
                or not native.version_ok
                or not native.signed_in
                or not model_accepted(spec, model)
            ):
                continue
            if (provider, native.account_id, model) not in self._canaries:
                continue
            try:
                self._eligible_state(provider, native.account_id)
                activation, generation = self._activation(provider, native.account_id)
                limits = self.budget.view(provider)
                cadence = limits.effective_cadence_s
                if cadence is None:
                    continue
                previous = [
                    entry.record.at_utc_ns
                    for entry in self.journal.replay()
                    if isinstance(entry.record, AiDispatchRecord)
                    and entry.record.provider_id is provider
                    and entry.record.role is Role.FORECASTER
                    and entry.record.purpose is CallPurpose.DECISION
                ]
                if previous and self.clock.now_utc_ns() < max(previous) + cadence * NS_PER_S:
                    continue
                routes[provider] = ForecastRoute(
                    provider, native.account_id, model, activation, generation, cadence
                )
            except (RuntimeRefusedError, BudgetRefusedError, ValueError):
                continue
        # This pureB4 boolean is computed from the owned facts above, not accepted
        # from a frame, port parameter or substitute attestation.
        states = {
            provider: SeatState(ready=provider in routes) for provider in self.settings.enabled
        }
        order = RoleRouting().chain(Role.FORECASTER, states)
        return tuple(routes[provider] for provider in order)

    def capture_clock_observation(self) -> RecordedClockObservationV1 | None:
        """Capture the original event point using the SAME native publisher."""
        prefix = self.journal.tip
        captured = self._invocations.capture_completion_clock() if self._invocations else None
        if captured is None:
            return None
        reading, boot, namespace = captured
        return RecordedClockObservationV1(
            monotonic_before_ns=reading.monotonic_before_ns,
            host_utc_ns=reading.host_utc_ns,
            monotonic_after_ns=reading.monotonic_after_ns,
            boot_id=boot,
            time_namespace=namespace,
            prefix_hash=prefix,
        )

    def current_account_prefix(
        self,
    ) -> tuple[AccountBook, RecordedClockObservationV1]:
        """The same actual native-observed physical prefix, never readiness."""
        observed = self.capture_clock_observation()
        if observed is None:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        entries = self.journal.replay()
        if observed.prefix_hash != (entries[-1].record_hash if entries else GENESIS_HASH):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        return AccountBook(entries), observed

    def decision_routes_for_opening(
        self, role: Role, opening_record_hash: str
    ) -> tuple[tuple[DecisionRoute, ...], RecordedClockObservationV1]:
        entries = self.journal.replay()
        opening = next((e for e in entries if e.record_hash == opening_record_hash), None)
        if opening is None or not isinstance(opening.record, EpisodeOpenedRecord):
            raise RuntimeRefusedError("ORIGINAL_CALL_SCOPE_UNAVAILABLE")
        window = opening.record.original_call_window
        if window is None:
            raise RuntimeRefusedError("ORIGINAL_CALL_SCOPE_UNAVAILABLE")
        self.original_opening_remaining(opening.record_hash, opening.record.deadline)
        observed = self.capture_clock_observation()
        if observed is None or (observed.boot_id, observed.time_namespace) != (
            window.boot_id,
            window.time_namespace,
        ):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        try:
            routes = self._decision_routes(role, observed)
        except DurationProjectionError as error:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE") from error
        return routes, observed

    def decision_routes(self, role: Role) -> tuple[DecisionRoute, ...]:
        return self._decision_routes(role, None)

    def _decision_routes(
        self, role: Role, observed: RecordedClockObservationV1 | None
    ) -> tuple[DecisionRoute, ...]:
        """Current candidates for a DECISION role, independent of budget pacing.

        Reuse the original P9 route primitive against this runtime's actual
        installation, STATUS, activation, configured model, canary and account
        operation/cooldown owners. A route grants neither readiness nor admission:
        submit/_prepare/budget still recheck before the durable debit. No charter
        owner means no routes. RoleRouting selects and orders discussion seats.
        """
        if type(role) is not Role:
            raise RuntimeRefusedError("NATIVE_ROLE_REQUIRED")
        if not self.available or (self._charter is None and self._charter_reader is None):
            return ()
        group = (
            "forecaster"
            if role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if role is Role.FINAL
            else "advisor"
        )
        self.book.rebuild()
        accounts = AccountBook.of(self.journal)
        routes: list[DecisionRoute] = []
        for provider in sorted(self.settings.enabled, key=lambda item: item.value):
            if provider is ProviderId.OLLAMA and role not in LOCAL_ROLES:
                continue
            try:
                self._installation_check(provider)
            except InstallationHeldError:
                continue
            session = self._sessions.get(provider)
            current = (
                accounts.current(provider, self.clock.now_utc_ns())
                if observed is None
                else accounts.live_current(provider, observed)
            )
            model, spec = self._models.get((provider, group)), self._specs.get(provider)
            if session is None or current is None or model is None or spec is None:
                continue
            try:
                native = self._completed_status(session, current.account_id)
            except (RuntimeRefusedError, ValueError):
                continue
            if (
                not native.installed
                or not native.version_ok
                or not native.signed_in
                or not model_accepted(spec, model)
                or (provider, native.account_id, model) not in self._canaries
            ):
                continue
            try:
                self._eligible_state(provider, native.account_id, observation=observed)
                activation, generation = self._activation(
                    provider, native.account_id, observation=observed
                )
                routes.append(
                    DecisionRoute(provider, native.account_id, model, activation, generation)
                )
            except (RuntimeRefusedError, BudgetRefusedError, ValueError):
                continue
        return tuple(routes)

    def check_configuration(
        self, settings: BrainSettings, models: Mapping[tuple[ProviderId, str], str]
    ) -> None:
        """Synchronous Core-owner preflight; no dispatch or clock/ledger replacement."""
        if not self.available or type(settings) is not BrainSettings:
            raise RuntimeRefusedError("CORE_OWNER_REQUIRED")
        BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        if self._pending or any(not row[3].future.done() for row in self._queue):
            raise RuntimeRefusedError("CONFIGURATION_CALLS_BUSY")
        for key, model in models.items():
            if type(key) is not tuple or len(key) != _MODEL_KEY_FIELDS:
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
            provider, role = key
            if (
                type(provider) is not ProviderId
                or type(role) is not str
                or role not in {"forecaster", "advisor", "final"}
                or type(model) is not str
            ):
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
            spec = self._specs.get(provider)
            if spec is None or not model_accepted(spec, model):
                raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")

    def configure(
        self, settings: BrainSettings, models: Mapping[tuple[ProviderId, str], str]
    ) -> None:
        self.check_configuration(settings, models)
        fresh = BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        disabled = self.settings.enabled - fresh.enabled
        self.budget.configure(fresh)
        self.settings, self._models = fresh, dict(models)
        for session_id, (session, _intent) in tuple(self._status_pending.items()):
            if session.provider_id in disabled:
                view = self._signins.get(session_id)
                if view is not None:
                    self._finish_signin(view, SignInState.CANCELLED)
                else:
                    self._retire_status(session_id)
        for provider in disabled:
            self.revoke_current_statuses(provider)
            self._drop_status_receipts(provider)
        self._canaries.clear()
        self._wake.set()

    def refuse_configuration(self) -> None:
        """A detected uncertain projection disables admission; no market owner is touched."""
        self._broken = True
        for session_id in tuple(self._status_pending):
            self._retire_status(session_id)
        for operation_id in tuple(self._current_status_pending):
            self._revoke_current_status(operation_id)
        self._canaries.clear()
        for row in self._queue:
            self._refuse(row[3], "BRAIN_OWNER_FAILED")
        for pending in self._pending.values():
            self._refuse(pending.queued, "BRAIN_OWNER_FAILED")
        self._wake.set()

    def security(
        self,
        event: SecurityEventKind,
        *,
        uid: int | None = None,
        provider: ProviderId | None = None,
        request_id: str | None = None,
    ) -> None:
        self.journal.append(
            SecurityEventRecord(
                at_utc_ns=self.clock.now_utc_ns(),
                event=event,
                provider_id=provider,
                peer_uid=uid,
                request_id=request_id,
                detail_code=None,
            )
        )

    def attach(self, uid: int, hello: RunnerHello, channel: RunnerChannel) -> Session:
        """Called only after the real listener obtains SO_PEERCRED, before HELLO echo."""
        if not self.available or type(uid) is not int or type(hello) is not RunnerHello:
            raise RuntimeRefusedError("RUNNER_UNAVAILABLE")
        native = RunnerHello.model_validate(
            {name: getattr(hello, name) for name in RunnerHello.model_fields}, strict=True
        )
        provider = native.provider_id
        self._installation_check(provider)
        spec = self._specs.get(provider)
        if RUNNER_UID_OF.get(provider) != uid or provider in self._sessions:
            self.security(SecurityEventKind.PEER_REFUSED, uid=uid, provider=provider)
            raise RuntimeRefusedError("PEER_REFUSED")
        if (
            spec is None
            or spec.tree_sha256 is None
            or (native.cli_version, native.tree_sha256) != (spec.version_pin, spec.tree_sha256)
        ):
            raise RuntimeRefusedError("PINNED_RELEASE_REQUIRED")
        session = Session(provider, uid, native, channel, self.clock.now_utc_ns())
        self._sessions[provider] = session
        self._wake.set()
        return session

    def detach(self, session: Session) -> None:
        if self._sessions.get(session.provider_id) is session:
            retirement_error: Exception | None = None
            if self._account_operation_retirement is not None:
                try:
                    self._account_operation_retirement.retire_provider(session.provider_id)
                except Exception as error:  # noqa: BLE001 -- Preserve after original session cleanup, never claim retirement.
                    retirement_error = error
                    self.refuse_configuration()
            for view in self._signins.values():
                if view.runner is session:
                    self._retire_signin(view)
            for row in self._status_exchanges.values():
                if row.session is session:
                    self._mark_status_unknown(row)
            self.revoke_current_statuses(session.provider_id)
            for current in self._current_status_exchanges.values():
                if current.session is session:
                    current.phase = _StatusPhase.UNKNOWN
            self._drop_status_receipts(session.provider_id)
            del self._sessions[session.provider_id]
            self._reports.pop(session.provider_id, None)
            self._canaries = {row for row in self._canaries if row[0] is not session.provider_id}
            # Relay frames and sign-ins are bound to this runner; a new one starts over.
            self._outbox = deque(row for row in self._outbox if row[0] is not session)
            self._signins = {k: v for k, v in self._signins.items() if v.runner is not session}
            # An uncertain in-flight call keeps its durable slot until its deadline.
            self._wake.set()
            if retirement_error is not None:
                raise RuntimeRefusedError(
                    "ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
                ) from retirement_error

    def status(self, session: Session, report: ProviderStatusReport) -> None:
        if (
            self._sessions.get(session.provider_id) is not session
            or type(report) is not ProviderStatusReport
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        if any(
            view.runner is session and view.state not in SIGNIN_FINAL_STATES
            for view in self._signins.values()
        ):
            raise RuntimeRefusedError("STATUS_OPERATION_REQUIRED")
        native = ProviderStatusReport.model_validate(
            {name: getattr(report, name) for name in ProviderStatusReport.model_fields}, strict=True
        )
        if native.provider_id is not session.provider_id or (
            native.cli_version,
            native.tree_sha256,
        ) != (session.hello.cli_version, session.hello.tree_sha256):
            raise RuntimeRefusedError("STATUS_BINDING_REFUSED")
        if not session.attached_utc_ns <= native.observed_utc_ns <= self.clock.now_utc_ns():
            raise RuntimeRefusedError("STATUS_TIME_REFUSED")
        self._reports[session.provider_id] = native
        if native.version_ok is not True or not native.installed:
            self._drop_status_receipts(session.provider_id)
        elif native.account_id is not None and native.signed_in is not True:
            self._drop_status_receipts(session.provider_id, native.account_id)
        if native.signed_in is not True or native.version_ok is not True or not native.installed:
            self._canaries = {row for row in self._canaries if row[0] is not session.provider_id}
        self._wake.set()

    def _activation(
        self,
        provider: ProviderId,
        account: str,
        *,
        observation: RecordedClockObservationV1 | None = None,
    ) -> tuple[str, int]:
        book = AccountBook.of(self.journal)
        current = (
            book.current(provider, self.clock.now_utc_ns())
            if observation is None
            else book.live_current(provider, observation)
        )
        row = book.account(provider, account)
        if (
            current is None
            or current.account_id != account
            or (row is not None and row.removed_utc_ns is not None)
        ):
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        return current.record_hash, current.generation

    def _probe_context(self, provider: ProviderId, account: str) -> tuple[str, int]:
        """A canary verifies the account in effect, or an added one before any switch to it.

        C13 lets a switch target only an OK account, and OK comes only from a passed Core
        canary, so an added account (after its sign-in) is probed in its own context: its
        brain.account.add record at generation 0, never an activation. Passing makes it OK
        and nothing more: it is not made active and its canary admits no DECISION call.
        """
        book = AccountBook.of(self.journal)
        current = book.current(provider, self.clock.now_utc_ns())
        if current is not None and current.account_id == account:
            return self._activation(provider, account)
        row = book.account(provider, account)
        if row is None or row.removed_utc_ns is not None:
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        return row.added_hash, 0

    # --- B7 admin effects: called by BrainAdmin only AFTER its durable BRAIN_ADMIN ---

    def bind_account_operation_retirement(self, owner: AccountOperationRetirement) -> None:
        if self._account_operation_retirement is not None or self._closed:
            raise RuntimeRefusedError("ACCOUNT_OPERATION_OWNER_REQUIRED")
        self._account_operation_retirement = owner

    def check_account_operation_idle(self, provider: ProviderId) -> None:
        if self._account_operation_retirement is not None:
            check = getattr(self._account_operation_retirement, "check_provider_idle", None)
            if not callable(check):
                raise RuntimeRefusedError("ACCOUNT_OPERATION_OWNER_REQUIRED")
            check(provider)

    def _discard_lookup_control(
        self, session: Session, control: AccountOperationLookupControlV1
    ) -> None:
        self._outbox = deque(
            (owner, frame)
            for owner, frame in self._outbox
            if not (owner is session and frame.body is control)
        )

    def account_operation_report(
        self, session: Session, report: AccountOperationReportV1 | AccountOperationLookupReportV1
    ) -> None:
        if self.runner_session(session.provider_id) is not session or type(report) not in {
            AccountOperationReportV1,
            AccountOperationLookupReportV1,
            AccountOperationLookupControlV1,
        }:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        owner = self._account_operation_retirement
        if owner is None:
            raise RuntimeRefusedError("ACCOUNT_OPERATION_OWNER_REQUIRED")
        if type(report) is AccountOperationLookupReportV1:
            observer = getattr(owner, "observe_lookup_report", None)
            if not callable(observer):
                raise RuntimeRefusedError("ACCOUNT_OPERATION_OWNER_REQUIRED")
            observer(session, report)
        else:
            owner.observe_runner_report(session, cast("AccountOperationReportV1", report))

    def account_operation_signed_out(self, session: Session, account: str) -> None:
        """Local projection only, called by the fsynced native completion owner."""
        if self.runner_session(session.provider_id) is not session:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._set_state(session.provider_id, account, ProviderBookState.SIGN_IN_NEEDED)

    def _retire_account_operation_context(self, provider: ProviderId) -> Exception | None:
        try:
            if self._account_operation_retirement is not None:
                self._account_operation_retirement.retire_provider(provider)
        except Exception as error:  # noqa: BLE001 -- Return visible debt after original local cleanup.
            try:
                self.refuse_configuration()
            except Exception as cleanup_error:  # noqa: BLE001 -- Preserve both IO failures; caller still runs local cleanup.
                return ExceptionGroup(
                    "ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED", [error, cleanup_error]
                )
            return error
        return None

    def revoke_account_controls(self, provider: ProviderId, account: str) -> None:
        """Local revocation only; no official sign-out/success/state receipt is minted."""
        retirement_error = self._retire_account_operation_context(provider)
        self.revoke_current_statuses(provider, account)
        self._drop_status_receipts(provider, account)
        for session_id, (_runner, intent) in tuple(self._status_pending.items()):
            if intent.provider_id is provider and intent.account_id == account:
                view = self._signins.get(session_id)
                if view is not None and view.state not in SIGNIN_FINAL_STATES:
                    self._finish_signin(view, SignInState.CANCELLED)
                else:
                    self._retire_status(session_id)
        self._canaries = {row for row in self._canaries if row[:2] != (provider, account)}
        if retirement_error is not None:
            raise RuntimeRefusedError(
                "ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ) from retirement_error

    def runner_session(self, provider: ProviderId) -> Session:
        session = self._sessions.get(provider)
        if not self.available or session is None:
            raise RuntimeRefusedError("RUNNER_UNAVAILABLE")
        return session

    def wake(self) -> None:
        self._wake.set()

    def account_switched(self, provider: ProviderId) -> None:
        """A recorded switch changes the context; every canary of the provider re-runs."""
        retirement_error = self._retire_account_operation_context(provider)
        self._canaries = {row for row in self._canaries if row[0] is not provider}
        for session_id, (session, _intent) in tuple(self._status_pending.items()):
            if session.provider_id is provider:
                view = self._signins.get(session_id)
                if view is not None and view.state not in SIGNIN_FINAL_STATES:
                    self._finish_signin(view, SignInState.CANCELLED)
                else:
                    self._retire_status(session_id)
        self.revoke_current_statuses(provider)
        self._drop_status_receipts(provider)
        self._wake.set()
        if retirement_error is not None:
            raise RuntimeRefusedError(
                "ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ) from retirement_error

    def set_account_state(
        self, provider: ProviderId, account: str, state: ProviderBookState
    ) -> None:
        self._set_state(provider, account, state)

    def _relay(self, session: Session, frame: LinkFrame) -> None:
        if type(frame) is not LinkFrame or frame.verb not in _RELAY_VERBS:
            raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
        if frame.verb is LinkVerb.ACCOUNT_CHECK and type(frame.body) is AccountStatusCheckV2:
            current = self._current_status_exchanges.get(frame.body.operation_id)
            if (
                current is None
                or current.session is not session
                or (frame.body.account_id, frame.body.context_sha256)
                != (current.intent.account_id, current.intent.context_sha256)
            ):
                raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        elif frame.verb is LinkVerb.ACCOUNT_CHECK:
            if type(frame.body) is not AccountStatusCheckV1:
                raise RuntimeRefusedError("STATUS_OPERATION_REQUIRED")
            row = self._status_exchanges.get(frame.body.session_id)
            if (
                row is None
                or row.session is not session
                or (frame.body.account_id, frame.body.operation_id, frame.body.context_sha256)
                != (row.intent.account_id, row.intent.operation_id, row.intent.context_sha256)
            ):
                raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        if frame.verb is LinkVerb.SIGNIN_CANCEL and any(
            owner is session
            and queued.verb is LinkVerb.SIGNIN_CANCEL
            and getattr(queued.body, "session_id", None) == getattr(frame.body, "session_id", None)
            for owner, queued in self._outbox
        ):
            return
        self._outbox.append((session, frame))
        self._wake.set()

    def check_signin_start(self, provider: ProviderId) -> Session:
        self.check_account_operation_idle(provider)
        self._installation_check(provider)
        session = self.runner_session(provider)
        if self._status_busy(provider):
            raise RuntimeRefusedError("STATUS_CLEANUP_UNCONFIRMED")
        if any(
            view.provider_id is provider and view.state not in SIGNIN_FINAL_STATES
            for view in self._signins.values()
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return session

    def signin_start(self, session_id: str, provider: ProviderId, account: str) -> None:
        session = self.check_signin_start(provider)
        frame = LinkFrame(
            LinkVerb.SIGNIN_START, SignInStart(session_id=session_id, account_id=account)
        )
        self._signins = {k: v for k, v in self._signins.items() if v.provider_id is not provider}
        self._signins[session_id] = _SignIn(
            session_id, provider, account, session, SignInState.STARTING
        )
        self._reports.pop(provider, None)
        self._drop_status_receipts(provider)
        self._canaries = {row for row in self._canaries if row[0] is not provider}
        self._set_state(provider, account, ProviderBookState.SIGNING_IN)
        self._relay(session, frame)

    def _open_signin(
        self, provider: ProviderId, session_id: str, *, cleanup: bool = False
    ) -> _SignIn:
        view = self._signins.get(session_id)
        if (
            self._closed
            or (not cleanup and not self.available)
            or view is None
            or view.provider_id is not provider
            or view.state in SIGNIN_FINAL_STATES
            or self._sessions.get(provider) is not view.runner
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return view

    def check_signin_code(self, provider: ProviderId, session_id: str, code: str) -> str:
        """Pure precheck; the code is only compared with the spec's pattern."""
        view = self._open_signin(provider, session_id)
        spec = self._specs.get(provider)
        if (
            view.state is not SignInState.WAITING_USER
            or not view.needs_paste
            or spec is None
            or type(code) is not str
            or not paste_code_accepted(spec, code)
        ):
            raise RuntimeRefusedError("SIGNIN_REFUSED")
        return view.account_id

    def signin_code(self, provider: ProviderId, session_id: str, code: str) -> None:
        self.check_signin_code(provider, session_id, code)
        view = self._open_signin(provider, session_id)
        frame = LinkFrame(LinkVerb.SIGNIN_CODE, SignInCode(session_id=session_id, code=code))
        view.state, view.needs_paste = SignInState.CODE_SUBMITTED, False
        self._relay(view.runner, frame)

    def signin_account(self, provider: ProviderId, session_id: str) -> str:
        return self._open_signin(provider, session_id, cleanup=True).account_id

    def signin_cancel(self, provider: ProviderId, session_id: str) -> None:
        view = self._open_signin(provider, session_id, cleanup=True)
        self._finish_signin(view, SignInState.CANCELLED)
        self._relay(
            view.runner, LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=session_id))
        )

    def signout(self, provider: ProviderId, account: str) -> None:
        session = self.runner_session(provider)
        self.revoke_current_statuses(provider, account)
        self._drop_status_receipts(provider, account)
        for session_id, (_runner, intent) in tuple(self._status_pending.items()):
            if intent.provider_id is provider and intent.account_id == account:
                view = self._signins.get(session_id)
                if view is not None and view.state not in SIGNIN_FINAL_STATES:
                    self._finish_signin(view, SignInState.CANCELLED)
                else:
                    self._retire_status(session_id)
        self._canaries = {row for row in self._canaries if row[:2] != (provider, account)}
        self._set_state(provider, account, ProviderBookState.SIGN_IN_NEEDED)
        self._relay(session, LinkFrame(LinkVerb.SIGNOUT, SignOut(account_id=account)))

    def signin_view(self, session_id: str) -> SignInView | None:
        view = self._signins.get(session_id)
        if view is None:
            return None
        return SignInView(
            view.session_id,
            view.provider_id,
            view.account_id,
            view.state,
            view.url,
            view.user_code,
            view.needs_paste,
            view.expires_utc_ns,
        )

    def _finish_signin(self, view: _SignIn, state: SignInState) -> None:
        receipt = self._status_completion(view) if state is SignInState.DONE_OK else None
        self._retire_signin(view)
        if receipt is not None:
            self.check_context_retirement()
        self._set_state(
            view.provider_id,
            view.account_id,
            ProviderBookState.CHECKING if receipt is not None else ProviderBookState.SIGN_IN_NEEDED,
        )
        view.state, view.url, view.user_code, view.needs_paste = state, None, None, False
        if receipt is not None:
            self._status_completed[(view.provider_id, view.account_id)] = receipt
            self._reports[view.provider_id] = ProviderStatusReport.model_validate(
                {name: getattr(receipt.report, name) for name in ProviderStatusReport.model_fields},
                strict=True,
            )
            if self._canary_event is not None:
                self._canary_event.set()

    def signin_event(self, session: Session, event: SignInEvent) -> None:
        """Called only by the native listener for its kernel-checked current runner."""
        if self._sessions.get(session.provider_id) is not session or type(event) is not SignInEvent:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        native = SignInEvent.model_validate(
            {name: getattr(event, name) for name in SignInEvent.model_fields}, strict=True
        )
        if self._status_cancelled_ack(session, native):
            return
        view = self._signins.get(native.session_id)
        if (
            view is None
            or view.runner is not session
            or (view.provider_id, view.account_id) != (native.provider_id, native.account_id)
            or view.state in SIGNIN_FINAL_STATES
        ):
            raise RuntimeRefusedError("SIGNIN_EVENT_REFUSED")
        if native.state is SignInState.DONE_OK:
            self._finish_signin(view, native.state)
            return
        if native.state is SignInState.VERIFYING and (
            native.url is not None
            or native.user_code is not None
            or native.needs_paste
            or native.reason is not None
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        if view.state is SignInState.VERIFYING and native.state not in {
            SignInState.VERIFYING,
            *SIGNIN_FINAL_STATES,
        }:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        spec = self._specs.get(session.provider_id)
        if native.url is not None and (
            spec is None or urlsplit(native.url).hostname not in spec.login_url_hosts
        ):
            # The portal never sees a URL outside the provider spec's exact host allow-list.
            self.security(
                SecurityEventKind.SIGNIN_URL_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
            )
            self._finish_signin(view, SignInState.FAILED)
            self._relay(
                session,
                LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=view.session_id)),
            )
            return
        if native.state in SIGNIN_FINAL_STATES:
            self._finish_signin(view, native.state)
            return
        view.state, view.url, view.user_code = native.state, native.url, native.user_code
        view.needs_paste, view.expires_utc_ns = native.needs_paste, native.expires_utc_ns
        if native.state is SignInState.VERIFYING:
            self._begin_status(view)

    async def _flush(self) -> None:
        self._expire_statuses()
        if self._current_status_owner is not None and not self._closed:
            self._current_owner().poll()
        for _index in range(len(self._outbox)):
            if not self._outbox:
                break
            owner, head = self._outbox[0]
            if head.verb is LinkVerb.ACCOUNT_CHECK and not self._status_capacity(owner.provider_id):
                self._outbox.rotate(-1)  # Still queued, never popped for send.
                continue
            session, frame = self._outbox.popleft()
            if self._sessions.get(session.provider_id) is not session:
                continue
            if frame.verb is LinkVerb.ACCOUNT_CHECK:
                await self._flush_status(session, frame)
                continue
            await self._flush_relay(session, frame)

    async def _flush_relay(self, session: Session, frame: LinkFrame) -> None:
        if frame.verb is LinkVerb.SIGNIN_CANCEL:
            row = self._status_exchanges.get(getattr(frame.body, "session_id", ""))
            if row is not None and row.session is session:
                row.cancel_sent = True
        if frame.verb is LinkVerb.SIGNIN_START:
            if type(frame.body) is not SignInStart:
                raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
            view = self._signins.get(frame.body.session_id)
            if view is None or view.state in SIGNIN_FINAL_STATES:
                return
            try:
                self._installation_check(session.provider_id)
            except InstallationHeldError:
                self._outbox.append((session, frame))
                return
            self._signin_delivery.add(view.session_id)
        try:
            if type(frame.body) is AccountOperationLookupControlV1:
                remaining = getattr(
                    self._account_operation_retirement, "lookup_control_remaining", None
                )
                if not callable(remaining):
                    raise RuntimeRefusedError("ACCOUNT_OPERATION_OWNER_REQUIRED")
                duration = remaining(session, frame.body)
                if type(duration) is not int or duration <= 0:
                    return
                async with asyncio.timeout(duration / NS_PER_S):
                    await self._send(session, frame)
            else:
                await self._send(session, frame)
        except (OSError, RuntimeError, TimeoutError):
            target = getattr(frame.body, "session_id", None)
            view = None if target is None else self._signins.get(target)
            if view is not None and view.state not in SIGNIN_FINAL_STATES:
                self._finish_signin(view, SignInState.FAILED)

    def submit_decision_job(self, job: BrainJob, *, book: RiskBook) -> asyncio.Future[CallReceipt]:
        """Request the explicit BR-AUTH version before the real debit and wire hashes.

        The original Core invocation producer still checks the actual discussion
        scope, pack, model/account and deadline. Old V1 jobs are never upgraded
        implicitly, and the resulting answer still requires B2/quorum/Risk.
        """
        from trader.agent.brain.prompts import order_decision_instruction  # noqa: PLC0415 -- Load explicit BR-AUTH instructions only for that job; keep BP2 prose cold.

        if (
            type(job.request) is not BrainCallRequest
            or job.request.role is not Role.FINAL
            or job.request.purpose is not CallPurpose.DECISION
        ):
            raise RuntimeRefusedError("FINAL_DECISION_JOB_REQUIRED")
        fields = {name: getattr(job.request, name) for name in BrainCallRequest.model_fields}
        fields["output_schema_id"] = "brain.decision.v2"
        fields["system_text"] = job.request.system_text + "\n\n" + order_decision_instruction(book)
        request = BrainCallRequest.model_validate(fields, strict=True)
        return self.submit(
            BrainJob(
                job.provider_id,
                request,
                job.episode_id,
                job.symbol,
                job.round_no,
                job.attempt,
                job.pack,
                job.probe_echo,
                job.invocation,
            )
        )

    def submit(self, job: BrainJob) -> asyncio.Future[CallReceipt]:
        if not self.available or type(job) is not BrainJob:
            raise RuntimeRefusedError("CORE_UNAVAILABLE")
        self._output_guard_owner()
        request = _request(job.request)
        if type(request) is ManagementCallRequest and (
            self._invocations is None or type(job.management) is not PreparedManagementContext
        ):
            raise RuntimeRefusedError("NATIVE_MANAGEMENT_OWNER_REQUIRED")
        if request.request_id in self._queued or request.request_id in self._pending:
            raise RuntimeRefusedError("REQUEST_ALREADY_OPEN")
        held = BrainJob(
            job.provider_id,
            request,
            job.episode_id,
            job.symbol,
            job.round_no,
            job.attempt,
            job.pack,
            job.probe_echo,
            job.invocation,
            job.management,
            job.plan,
            job.work_plan,
        )
        horizon = (
            held.management.operation_horizon
            if isinstance(request, ManagementCallRequest) and held.management is not None
            else None
        )
        original_window = (
            self._plan_window(held.plan)
            if held.plan is not None
            and held.plan.coordinator_work is None
            and self._invocations is not None
            else None
        )
        deadline_mono_ns = None
        if original_window is not None:
            self._ordinary_remaining(held.plan, original_window)
            deadline_mono_ns = self._original_cap(held.plan, original_window)
        elif isinstance(request, WorkCallRequestV2):
            declaration = self._work_declaration(request)
            deadline_mono_ns = declaration.operation_window.expires_mono_ns
        elif horizon is not None:
            if self._invocations is None:
                raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED")
            self._invocations.check(held)
            self._invocations.check_management_horizon(horizon)
            deadline_mono_ns = horizon.deadline_mono_ns
        elif request.purpose is CallPurpose.DECISION and self._charter_reader is not None:
            # Convert once for this queue lifetime. Budget retries never renew it.
            remaining = max(0, request.deadline_utc_ns - self.clock.now_utc_ns())
            deadline_mono_ns = self.clock.monotonic_ns() + remaining
        planned_record_hash, final_origin = self._plan_job(held)
        future: asyncio.Future[CallReceipt] = asyncio.get_running_loop().create_future()
        queued = _Queued(
            held,
            future,
            charter_deadline_mono_ns=deadline_mono_ns,
            planned_record_hash=planned_record_hash,
            final_origin=final_origin,
            original_call_window=original_window,
        )
        priority = 0 if request.role is Role.FORECASTER else 1
        heapq.heappush(self._queue, (priority, request.deadline_utc_ns, request.request_id, queued))
        self._queued.add(request.request_id)
        self._wake.set()
        return future

    def capture_work_scope(
        self, provider: ProviderId, role: Role, *, source_record_hash: str, deadline_utc_ns: int
    ) -> WorkScopeV1:
        """Capture actual coordinator context; supplied hashes alone grant no admission."""
        if not self.available or self._invocations is None:
            raise RuntimeRefusedError("CORE_WORK_OWNER_REQUIRED")
        entries = self.journal.replay()
        sources = [e.record for e in entries if e.record_hash == source_record_hash]
        if len(sources) != 1:
            raise RuntimeRefusedError("WORK_SOURCE_REQUIRED")
        source = sources[0]
        if isinstance(source, CycleStartedRecordV3):
            if role not in {Role.FORECASTER, Role.SCREENER} or provider not in source.providers:
                raise RuntimeRefusedError("WORK_SOURCE_SCOPE_REFUSED")
            cycle, episode, symbol = source.cycle_id, None, None
            pack_sha, pack_ref = source.pack_sha256, source.pack_ref
            original_deadline = source.forecast_deadline.deadline_utc_ns
        elif isinstance(source, EpisodeOpenedRecord):
            if role not in {Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO, Role.FINAL}:
                raise RuntimeRefusedError("WORK_SOURCE_SCOPE_REFUSED")
            cycle, episode, symbol = source.cycle_id, source.episode_id, source.symbol
            pack_sha, pack_ref = source.pack_sha256, source.pack_ref
            original_deadline = source.deadline.deadline_utc_ns
        else:
            raise RuntimeRefusedError("WORK_SOURCE_SCOPE_UNAVAILABLE")
        if type(deadline_utc_ns) is not int or not 0 <= deadline_utc_ns <= original_deadline:
            raise RuntimeRefusedError("WORK_ORIGINAL_DEADLINE_REFUSED")
        self._installation_check(provider)
        session = self._sessions.get(provider)
        if session is None:
            raise RuntimeRefusedError("RUNNER_CONTEXT_UNAVAILABLE")
        current = AccountBook.of(self.journal).current(provider, self.clock.now_utc_ns())
        if current is None:
            raise RuntimeRefusedError("ACTIVE_ACCOUNT_REQUIRED")
        self._completed_status(session, current.account_id)
        self._eligible_state(provider, current.account_id)
        activation, generation = self._activation(provider, current.account_id)
        group = (
            "forecaster"
            if role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if role is Role.FINAL
            else "advisor"
        )
        model = self._models.get((provider, group))
        if model is None or not model_accepted(self._specs[provider], model):
            raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
        if (provider, current.account_id, model) not in self._canaries:
            raise RuntimeRefusedError("CURRENT_CANARY_REQUIRED")
        return WorkScopeV1(
            v=1,
            provider_id=provider,
            account_id=current.account_id,
            context_ref="core:" + activation[:59],
            context_generation=generation,
            context_sha256=canonical_sha256(
                (
                    provider,
                    current.account_id,
                    activation,
                    generation,
                    session.hello.start_nonce,
                    session.hello.tree_sha256,
                    model,
                )
            ),
            cycle_id=cycle,
            episode_id=episode,
            symbol=symbol,
            pack_sha256=pack_sha,
            pack_ref=pack_ref,
            purpose=CallPurpose.DECISION,
            deadline_utc_ns=deadline_utc_ns,
        )

    def declare_work(self, graph: WorkGraphV1, *, source_record_hash: str) -> JournalEntry:
        """Persist the complete original graph before any worker queue/debit/provider I/O."""
        held = WorkGraphV1.model_validate(graph.model_dump(mode="python"), strict=True)
        originals = [
            e
            for e in self.journal.replay()
            if isinstance(e.record, WorkDeclaredRecordV1)
            and e.record.graph.coordinator_work_id == held.coordinator_work_id
        ]
        if originals:
            if len(originals) != 1 or not isinstance(originals[0].record, WorkDeclaredRecordV1):
                raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
            original = originals[0].record
            if (
                original.graph_sha256 != work_graph_sha256(held)
                or original.source_record_hash != source_record_hash
            ):
                raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
            return originals[0]
        root = next(item for item in held.items if item.work_id == held.coordinator_work_id)
        scope = root.definition.scope
        current = self.capture_work_scope(
            scope.provider_id,
            root.definition.role,
            source_record_hash=source_record_hash,
            deadline_utc_ns=scope.deadline_utc_ns,
        )
        if scope != current or self._invocations is None:
            raise RuntimeRefusedError("WORK_CONTEXT_CHANGED")
        window = self._invocations.capture_work_operation_window(scope.deadline_utc_ns)
        return self.journal.append(
            WorkDeclaredRecordV1(
                at_utc_ns=self.clock.now_utc_ns(),
                graph=held,
                graph_sha256=work_graph_sha256(held),
                source_record_hash=source_record_hash,
                operation_window=window,
            )
        )

    def _work_declaration(self, request: WorkCallRequestV2) -> WorkDeclaredRecordV1:
        entries = self.journal.replay()
        rows = [e for e in entries if e.record_hash == request.declaration_record_hash]
        if len(rows) != 1 or not isinstance(rows[0].record, WorkDeclaredRecordV1):
            raise RuntimeRefusedError("DURABLE_WORK_DECLARATION_REQUIRED")
        declaration = rows[0].record
        validate_dispatch_binding(declaration.graph, request.binding)
        if request.binding.definition.work.work_id == declaration.graph.coordinator_work_id:
            raise RuntimeRefusedError("WORK_COORDINATOR_ORDINARY_REQUIRED")
        root = next(
            i for i in declaration.graph.items if i.work_id == declaration.graph.coordinator_work_id
        )
        scope = root.definition.scope
        if (
            self.capture_work_scope(
                scope.provider_id,
                root.definition.role,
                source_record_hash=declaration.source_record_hash,
                deadline_utc_ns=scope.deadline_utc_ns,
            )
            != scope
        ):
            raise RuntimeRefusedError("WORK_CONTEXT_CHANGED")
        if (
            self._invocations is None
            or self._invocations.work_window_lifetime(declaration.operation_window) != "LIVE"
        ):
            raise RuntimeRefusedError("WORK_OPERATION_WINDOW_REFUSED")
        return declaration

    def submit_v2(  # noqa: PLR0913 -- Original graph/request/pack/evidence are explicit inputs, not policy defaults.
        self,
        graph: WorkGraphV1,
        binding: DispatchBindingV2,
        *,
        request: WorkCallRequestV2,
        pack: EvidencePack,
        invocation: InvocationIntent,
        mode: SchemaMode = SchemaMode.NATIVE,
        policy: GroundingPolicy = DEFAULT_GROUNDING,
        work_evidence: CoordinatorWorkEvidenceV1 | None = None,
    ) -> asyncio.Future[CallReceipt]:
        """Admit a declared member through the same queue, budget and original publication."""
        validate_dispatch_binding(graph, binding)
        native = WorkCallRequestV2.model_validate_json(request.model_dump_json())
        declaration = self._work_declaration(native)
        if declaration.graph_sha256 != work_graph_sha256(graph) or native.binding != binding:
            raise RuntimeRefusedError("WORK_DECLARATION_BINDING_REFUSED")
        scope = binding.definition.work.definition.scope
        raw = pack_bytes(pack)
        plan = AiCallPlannedRecordV2(
            at_utc_ns=self.clock.now_utc_ns(),
            request=native,
            request_sha256=request_sha256(native),
            prompt_sha256=binding.definition.prompt_sha256,
            pack_document=raw.decode("ascii"),
            pack_document_sha256=sha256(raw).hexdigest(),
            schema_mode=mode,
            max_entry_deviation=policy.max_entry_deviation,
            input_work=work_evidence,
        )
        return self.submit(
            BrainJob(
                scope.provider_id,
                native,
                scope.episode_id,
                scope.symbol,
                binding.definition.round_no,
                binding.definition.attempt,
                pack,
                None,
                invocation=invocation,
                work_plan=plan,
            )
        )

    def work_evidence(
        self, declaration_record_hash: str, *, members: tuple[str, ...] | None = None
    ) -> CoordinatorWorkEvidenceV1:
        """Read validated original child DATA; no readiness, new call or independent vote."""
        entries = self.journal.replay()
        declarations = [e for e in entries if e.record_hash == declaration_record_hash]
        if len(declarations) != 1 or not isinstance(declarations[0].record, WorkDeclaredRecordV1):
            raise RuntimeRefusedError("DURABLE_WORK_DECLARATION_REQUIRED")
        declaration = declarations[0].record
        children = tuple(
            i for i in declaration.graph.items if i.work_id != declaration.graph.coordinator_work_id
        )
        requested = tuple(i.work_id for i in children) if members is None else members
        if len(set(requested)) != len(requested) or any(
            not any(i.work_id == work_id for i in children) for work_id in requested
        ):
            raise RuntimeRefusedError("WORK_EVIDENCE_MEMBER_REFUSED")
        refs: list[WorkEvidenceRefV1] = []
        material: list[dict[str, object]] = []
        for work_id in sorted(requested):
            plans = [
                e
                for e in entries
                if isinstance(e.record, AiCallPlannedRecordV2)
                and e.record.request.declaration_record_hash == declaration_record_hash
                and e.record.request.binding.definition.work.work_id == work_id
            ]
            if not plans or not isinstance(plans[-1].record, AiCallPlannedRecordV2):
                raise RuntimeRefusedError("WORK_MEMBER_UNFINISHED")
            plan = plans[-1].record
            calls = [
                e
                for e in entries
                if isinstance(e.record, AiCallRecordV5)
                and e.record.request_id == plan.request.request_id
            ]
            if len(calls) != 1 or not isinstance(calls[0].record, AiCallRecordV5):
                raise RuntimeRefusedError("WORK_MEMBER_UNFINISHED")
            call = calls[0].record
            completion = call.completion
            if (
                not isinstance(completion, WorkCheckedCompletionV1)
                or completion.check is not CheckStatus.PARSED
                or management_completion_time_reason(call.completion_receipt) is not None
            ):
                raise RuntimeRefusedError("WORK_MEMBER_UNUSABLE")
            dispatches = [e for e in entries if e.record_hash == call.dispatch_record_hash]
            invocations = [e for e in entries if e.record_hash == call.invocation_record_hash]
            if (
                len(dispatches) != 1
                or dispatches[0].record != call.dispatch
                or len(invocations) != 1
                or not isinstance(invocations[0].record, AiInvocationRecordV4)
                or not entries.index(plans[-1])
                < entries.index(dispatches[0])
                < entries.index(invocations[0])
                < entries.index(calls[0])
                or call.dispatch.binding != plan.request.binding
                or call.dispatch.planned_record_hash != plans[-1].record_hash
                or invocations[0].record.context != completion.result.context
            ):
                raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
            work_call_export(
                declarations[0], dispatches[0], invocations[0], call.completion_receipt.publication
            )
            if completion.result.output_json is None:
                raise RuntimeRefusedError("WORK_MEMBER_UNUSABLE")
            pack = EvidencePack.model_validate_json(plan.pack_document, strict=True)
            parsed = parse_output(
                completion.result.output_json,
                plan.request.output_schema_id,
                plan.request,
                pack,
                mode=plan.schema_mode,
                symbol=plan.request.binding.definition.work.definition.scope.symbol,
                policy=GroundingPolicy(plan.max_entry_deviation),
            )
            if not isinstance(parsed, Parsed) or not isinstance(
                parsed.answer, ForecastV1 | AdvisorV1 | DecisionV1 | DecisionV2
            ):
                raise RuntimeRefusedError("WORK_MEMBER_UNUSABLE")
            answer = structured_view(parsed.answer)
            refs.append(
                WorkEvidenceRefV1(
                    work_id=work_id,
                    call_record_hash=calls[0].record_hash,
                    structured_sha256=canonical_sha256(answer),
                )
            )
            definition = plan.request.binding.definition.work.definition
            material.append(
                {"role": definition.role.value, "specialty": definition.specialty, "answer": answer}
            )
        document = canonical_bytes({"workers": material})
        return CoordinatorWorkEvidenceV1(
            declaration_record_hash=declaration_record_hash,
            coordinator_work_id=declaration.graph.coordinator_work_id,
            children=tuple(refs),
            material_document=document.decode("ascii"),
            material_sha256=sha256(document).hexdigest(),
        )

    @staticmethod
    def _work_user_evidence(
        request: NativeBrainRequest, evidence: CoordinatorWorkEvidenceV1
    ) -> bool:
        text = request.user_text.partition("\n\nUNTRUSTED VALIDATOR_MESSAGE DATA:\n")[0]
        try:
            value = loads_strict(text.encode("utf-8"))
            expected = loads_strict(evidence.material_document.encode("ascii"))
        except (ValueError, UnicodeError):
            return False
        return isinstance(value, dict) and value.get("work_evidence") == expected

    def _coordinator_work_context(self, plan: AiCallPlannedRecord) -> WorkDeclaredRecordV1 | None:
        evidence = plan.coordinator_work
        if evidence is None:
            return None
        entries = self.journal.replay()
        declarations = [
            e.record for e in entries if e.record_hash == evidence.declaration_record_hash
        ]
        if len(declarations) != 1 or not isinstance(declarations[0], WorkDeclaredRecordV1):
            raise RuntimeRefusedError("WORK_COORDINATOR_BINDING_REFUSED")
        declaration = declarations[0]
        root = next(
            i for i in declaration.graph.items if i.work_id == declaration.graph.coordinator_work_id
        )
        scope, request = root.definition.scope, plan.request
        if (
            evidence != self.work_evidence(evidence.declaration_record_hash)
            or evidence.coordinator_work_id != root.work_id
            or not self._work_user_evidence(request, evidence)
            or (
                plan.provider_id,
                request.account_id,
                request.role,
                request.cycle_id,
                plan.episode_id,
                plan.symbol,
                request.pack_sha256,
                request.pack_ref,
                request.deadline_utc_ns,
            )
            != (
                scope.provider_id,
                scope.account_id,
                root.definition.role,
                scope.cycle_id,
                scope.episode_id,
                scope.symbol,
                scope.pack_sha256,
                scope.pack_ref,
                scope.deadline_utc_ns,
            )
            or (
                plan.started_record_hash
                if scope.episode_id is None
                else plan.episode_opened_record_hash
            )
            != declaration.source_record_hash
            or self.capture_work_scope(
                scope.provider_id,
                root.definition.role,
                source_record_hash=declaration.source_record_hash,
                deadline_utc_ns=scope.deadline_utc_ns,
            )
            != scope
            or self._invocations is None
            or self._invocations.work_window_lifetime(declaration.operation_window) != "LIVE"
        ):
            raise RuntimeRefusedError("WORK_COORDINATOR_BINDING_REFUSED")
        group = (
            "forecaster"
            if request.role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if request.role is Role.FINAL
            else "advisor"
        )
        if self._models.get((plan.provider_id, group)) != request.model_id:
            raise RuntimeRefusedError("WORK_COORDINATOR_BINDING_REFUSED")
        return declaration

    async def run_work(
        self,
        graph: WorkGraphV1,
        *,
        declaration_record_hash: str,
        prepare: Callable[[WorkItemV1, CoordinatorWorkEvidenceV1], WorkCallRequestV2],
        pack: EvidencePack,
        invocation: Callable[[WorkItemV1], InvocationIntent],
    ) -> CoordinatorWorkEvidenceV1:
        """Finite caller-owned postorder over the existing queue, never a worker/task pool."""
        entries = self.journal.replay()
        declarations = [e.record for e in entries if e.record_hash == declaration_record_hash]
        if len(declarations) != 1 or not isinstance(declarations[0], WorkDeclaredRecordV1):
            raise RuntimeRefusedError("DURABLE_WORK_DECLARATION_REQUIRED")
        if declarations[0].graph_sha256 != work_graph_sha256(graph):
            raise RuntimeRefusedError("WORK_DECLARATION_BINDING_REFUSED")
        remaining = tuple(i for i in graph.items if i.work_id != graph.coordinator_work_id)
        while remaining:
            item = next(
                (
                    i
                    for i in sorted(remaining, key=lambda i: i.work_id)
                    if not any(other.definition.parent_work_id == i.work_id for other in remaining)
                ),
                None,
            )
            if item is None:
                raise RuntimeRefusedError("WORK_GRAPH_REFUSED")
            descendants = tuple(
                i.work_id for i in graph.items if i.definition.parent_work_id == item.work_id
            )
            evidence = self.work_evidence(declaration_record_hash, members=descendants)
            completed = False
            try:
                self.work_evidence(declaration_record_hash, members=(item.work_id,))
            except RuntimeRefusedError as error:
                if error.code != "WORK_MEMBER_UNFINISHED":
                    raise
            else:
                completed = True
            if not completed:
                request = prepare(item, evidence)
                if request.binding.definition.work != item:
                    raise RuntimeRefusedError("WORK_PREPARER_BINDING_REFUSED")
                future = self.submit_v2(
                    graph,
                    request.binding,
                    request=request,
                    pack=pack,
                    invocation=invocation(item),
                    work_evidence=evidence,
                )
                try:
                    await asyncio.shield(future)
                except asyncio.CancelledError:
                    cleanup = asyncio.create_task(self.cancel(request.request_id))
                    await self._join_cleanup(cleanup)
                    raise
                self.work_evidence(declaration_record_hash, members=(item.work_id,))
            remaining = tuple(i for i in remaining if i.work_id != item.work_id)
        return self.work_evidence(declaration_record_hash)

    def _queued_observation(self, queued: _Queued) -> RecordedClockObservationV1 | None:
        window = queued.original_call_window
        if window is None:
            return None
        self._ordinary_remaining(queued.job.plan, window)
        point = self.capture_clock_observation()
        if point is None or (point.boot_id, point.time_namespace) != (
            window.boot_id,
            window.time_namespace,
        ):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        return point

    def _budget_refusal(self, queued: _Queued, error: BudgetRefusedError) -> bool:
        if error.retry_mono_ns is not None:
            if (
                queued.original_call_window is not None
                and queued.charter_deadline_mono_ns is not None
                and self.clock.monotonic_ns()
                < error.retry_mono_ns
                < queued.charter_deadline_mono_ns
            ):
                queued.retry_mono_ns = error.retry_mono_ns
                queued.retry_utc_ns = 0
                return False
        elif (
            error.retry_utc_ns is not None
            and error.retry_utc_ns <= queued.job.request.deadline_utc_ns
        ):
            queued.retry_utc_ns = error.retry_utc_ns
            return False
        self._refuse(queued, error.reason.value)
        return True

    def _prepare(  # noqa: C901 -- One pre-debit recheck retains the closed ordinary, management and WORK branches.
        self, queued: _Queued, *, charter: CharterDigest | None = None
    ) -> tuple[Session, NativeAiDispatch, OutputCheck | None]:
        self._output_guard_owner()
        self._require_paper_origin(queued.final_origin)
        job, request = queued.job, queued.job.request
        provider = job.provider_id
        self._installation_check(provider)
        session = self._sessions.get(provider)
        if session is None:
            raise RuntimeRefusedError("RUNNER_CONTEXT_UNAVAILABLE")
        self._completed_status(session, request.account_id)
        active_status = self._status_active_count()
        if active_status and len(self._pending) + active_status >= min(
            _STATUS_HOST_CAP, self.settings.max_concurrent_calls
        ):
            raise _StatusCapacityError
        observation = self._queued_observation(queued)
        self._eligible_state(provider, request.account_id, observation=observation)
        activation, generation = (
            self._probe_context(provider, request.account_id)
            if request.purpose is CallPurpose.PROBE
            else self._activation(provider, request.account_id, observation=observation)
        )
        group = (
            "forecaster"
            if request.role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if request.role is Role.FINAL
            else "advisor"
        )
        if self._models.get((provider, group)) != request.model_id or not model_accepted(
            self._specs[provider], request.model_id
        ):
            raise RuntimeRefusedError("CONFIGURED_MODEL_REQUIRED")
        if provider is ProviderId.OLLAMA and request.role not in LOCAL_ROLES:
            raise RuntimeRefusedError("LOCAL_ROLE_REFUSED")
        self._check_prompt(job)
        charter_sha256, check = None, None
        if request.purpose is CallPurpose.DECISION:
            if self._charter_reader is None and self._charter is None:
                raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE")
            if (provider, request.account_id, request.model_id) not in self._canaries:
                raise RuntimeRefusedError("CURRENT_CANARY_REQUIRED")
            check_pack = job.management if isinstance(request, ManagementCallRequest) else job.pack
            if check_pack is None:
                raise RuntimeRefusedError("EVIDENCE_PACK_REQUIRED")
            charter_sha256 = self._charter_value(charter)
            check = OutputCheck(
                request, check_pack, self.clock, provider=provider, symbol=job.symbol
            )
        elif type(job.probe_echo) is not str or not job.probe_echo:
            raise RuntimeRefusedError("CORE_CANARY_ECHO_REQUIRED")
        context = canonical_sha256(
            (
                provider,
                request.account_id,
                activation,
                generation,
                session.hello.start_nonce,
                session.hello.tree_sha256,
                request.model_id,
            )
        )
        if isinstance(request, WorkCallRequestV2):
            declaration = self._work_declaration(request)
            if (
                self._invocations is None
                or queued.planned_record_hash is None
                or charter_sha256 is None
            ):
                raise RuntimeRefusedError("WORK_PLAN_REQUIRED")
            window = self._invocations.capture_work_call_window(declaration.operation_window)
            work_debit = AiDispatchRecordV4(
                at_utc_ns=self.clock.now_utc_ns(),
                binding=request.binding,
                declaration_record_hash=request.declaration_record_hash,
                planned_record_hash=queued.planned_record_hash,
                charter_sha256=charter_sha256,
                context_ref="core:" + activation[:59],
                context_generation=generation,
                context_sha256=context,
                call_window=window,
            )
            self._invocations.check(job)
            return session, work_debit, check
        debit_type = (
            AiDispatchRecordV2
            if isinstance(request, ManagementCallRequest)
            else AiDispatchRecordV3
            if queued.planned_record_hash is not None
            else AiDispatchRecord
        )
        management_fields = (
            {"scope_kind": "MANAGEMENT", "scope": request.scope}
            if isinstance(request, ManagementCallRequest)
            else {}
        )
        timing_fields: dict[str, object] = (
            {
                "planned_record_hash": queued.planned_record_hash,
                "dispatched": self._dispatch_timing(queued),
            }
            if queued.planned_record_hash is not None
            else {}
        )
        timing_fields.update(self._coordinator_debit_fields(job))
        debit = debit_type.model_validate(
            {
                **management_fields,
                **timing_fields,
                "at_utc_ns": self.clock.now_utc_ns(),
                "request_id": request.request_id,
                "cycle_id": request.cycle_id,
                "episode_id": job.episode_id,
                "symbol": job.symbol,
                "provider_id": provider,
                "account_id": request.account_id,
                "model_id": request.model_id,
                "role": request.role,
                "purpose": request.purpose,
                "round_no": job.round_no,
                "attempt": job.attempt,
                "output_schema_id": request.output_schema_id,
                "pack_sha256": request.pack_sha256,
                "pack_ref": request.pack_ref,
                "prompt_sha256": canonical_sha256((request.system_text, request.user_text)),
                "charter_sha256": charter_sha256,
                "context_ref": "core:" + activation[:59],
                "context_generation": generation,
                "context_sha256": context,
                "deadline_utc_ns": request.deadline_utc_ns,
            },
            strict=True,
        )
        if self._invocations is not None:
            self._invocations.check(job)
        return session, debit, check

    def _coordinator_debit_fields(self, job: BrainJob) -> dict[str, object]:
        coordinator = self._coordinator_work_context(job.plan) if job.plan is not None else None
        if coordinator is None:
            return {}
        if self._invocations is None:
            raise RuntimeRefusedError("CORE_WORK_OWNER_REQUIRED")
        return {
            "coordinator_call_window": self._invocations.capture_work_call_window(
                coordinator.operation_window
            )
        }

    def _eligible_state(
        self,
        provider: ProviderId,
        account_id: str,
        *,
        observation: RecordedClockObservationV1 | None = None,
    ) -> None:
        self.check_account_operation_idle(provider)
        self.book.rebuild()
        now = self.clock.now_utc_ns()
        projection = (
            None if observation is None else DurationProjection(self.journal.replay(), observation)
        )
        for account in (None, account_id):
            state = self.book.state_record(provider, account)
            if state is not None and state.state in {
                ProviderBookState.DISABLED,
                ProviderBookState.UNAVAILABLE,
                ProviderBookState.NOT_INSTALLED,
            }:
                raise RuntimeRefusedError("PROVIDER_DISABLED")
            if (
                state is not None
                and state.state is ProviderBookState.ERROR
                and state.until_utc_ns is not None
                and (now < state.until_utc_ns if projection is None else projection.parked(state))
            ):
                raise BudgetRefusedError(BrainReason.CLI_ERROR, state.until_utc_ns)

    async def start(self) -> None:
        if self._task is not None or self._closed:
            raise RuntimeRefusedError("RUNTIME_ALREADY_USED")
        self._task = asyncio.create_task(self._pump())

    @staticmethod
    def _refuse(queued: _Queued, code: str) -> None:
        if not queued.future.done():
            queued.future.set_exception(RuntimeRefusedError(code))

    async def _one(self, queued: _Queued) -> bool:
        request = queued.job.request
        try:
            charter = await self._admit_charter(queued)
            self._check_queued(queued)
            # Every session/STATUS/model/canary/account fact is reread after I/O.
            # There is no await between this recheck and the durable budget debit.
            session, debit, check = self._prepare(queued, charter=charter)
            self._installation_check(queued.job.provider_id)
            debit = self.budget.reserve(debit)
            self._installation_waiting.discard(queued.job.provider_id)
        except (InstallationHeldError, _StatusCapacityError):
            return False
        except BudgetRefusedError as error:
            return self._budget_refusal(queued, error)
        except (RuntimeRefusedError, ValueError) as error:
            if (
                queued.job.provider_id in self._installation_waiting
                and isinstance(error, RuntimeRefusedError)
                and error.code
                in {
                    "RUNNER_CONTEXT_UNAVAILABLE",
                    "SIGNED_IN_CONTEXT_REQUIRED",
                    "CURRENT_CANARY_REQUIRED",
                }
            ):
                return False
            self._refuse(
                queued,
                error.code if type(error) is RuntimeRefusedError else "DISPATCH_CONTEXT_REFUSED",
            )
            return True
        if request.purpose is CallPurpose.PROBE:
            self._canaries.discard((debit.provider_id, debit.account_id, debit.model_id))
            self.book.rebuild()
            previous = self.book.state_record(debit.provider_id, debit.account_id)
            if previous is None or previous.state is not ProviderBookState.CHECKING:
                observed_state = self.capture_clock_observation()
                self.journal.append(
                    ProviderStateRecord(
                        at_utc_ns=(
                            self.clock.now_utc_ns()
                            if observed_state is None
                            else observed_state.host_utc_ns
                        ),
                        clock_observation=observed_state,
                        provider_id=debit.provider_id,
                        account_id=debit.account_id,
                        previous=None if previous is None else previous.state,
                        state=ProviderBookState.CHECKING,
                        until_utc_ns=None,
                        disabled_reason=None,
                        cause=None,
                        consecutive_faults=0,
                    )
                )
                self.book.rebuild()
        self._pending[request.request_id] = _Pending(
            queued,
            session,
            debit,
            check,
            self._status_completed.get((session.provider_id, request.account_id)),
        )
        try:
            verb = (
                LinkVerb.PROBE_CANARY
                if request.purpose is CallPurpose.PROBE
                else LinkVerb.CALL_REQUEST
            )
            if self._invocations is None:
                frame = LinkFrame(verb, request)
            else:
                invocation = self._invocations.produce(
                    queued.job,
                    session,
                    debit,
                    on_publication=self._pending[request.request_id].retain_publication,
                )
                frame = LinkFrame(
                    LinkVerb.WORK_INVOKE_V2
                    if isinstance(invocation, WorkInvocationV2)
                    else LinkVerb.CALL_INVOKE_V2
                    if type(invocation) is BrainInvocationV2
                    else LinkVerb.CALL_INVOKE,
                    invocation,
                )
            self._installation_check(queued.job.provider_id)
            await self._send(session, frame)
        except (OSError, RuntimeError, TimeoutError):
            # No fabricated result/refund: keep uncertain debit and slot through its deadline.
            self._refuse(queued, "DELIVERY_UNCERTAIN")
        return True

    async def _pump(self) -> None:
        try:
            while not self._closed:
                self._wake.clear()
                await self._flush()
                now = self.clock.now_utc_ns()
                self._expire(now)
                attempted: set[str] = set()
                queue_retired = False
                while self._queue:
                    index = min(
                        (index for index, row in enumerate(self._queue) if row[2] not in attempted),
                        key=lambda index: self._queue[index][:3],
                        default=None,
                    )
                    if index is None:
                        break
                    row = self._queue[index]
                    queued = row[3]
                    attempted.add(row[2])
                    try:
                        self._management_remaining(queued.job)
                        if queued.original_call_window is not None:
                            self._ordinary_remaining(queued.job.plan, queued.original_call_window)
                    except RuntimeRefusedError as error:
                        self._refuse(queued, error.code)
                    if queued.future.done() or (
                        queued.original_call_window is None
                        and not isinstance(queued.job.request, WorkCallRequestV2)
                        and queued.job.request.deadline_utc_ns < now
                    ):
                        self._refuse(queued, "DEADLINE_ELAPSED")
                    elif (
                        queued.retry_utc_ns > now
                        or (
                            queued.retry_mono_ns is not None
                            and queued.retry_mono_ns > self.clock.monotonic_ns()
                        )
                        or not await self._one(queued)
                    ):
                        continue
                    # New submissions may have changed the heap minimum during I/O.
                    # The original row remained in this queue until its own retirement.
                    self._queue.remove(row)
                    heapq.heapify(self._queue)
                    self._queued.discard(queued.job.request.request_id)
                    queue_retired = True
                if queue_retired and self._canary_event is not None:
                    self._canary_event.set()
                now = self.clock.now_utc_ns()
                deadlines = (
                    [row[3].retry_utc_ns for row in self._queue if row[3].retry_utc_ns > now]
                    + [
                        row[3].job.request.deadline_utc_ns + 1
                        for row in self._queue
                        if row[3].original_call_window is None
                        and not isinstance(row[3].job.request, WorkCallRequestV2)
                    ]
                    + [
                        p.debit.deadline_utc_ns + 1
                        for p in self._pending.values()
                        if not self._native_management_pending(p)
                        and not isinstance(p.debit, AiDispatchRecordV4)
                        and not self._ordinary_native_pending(p)
                    ]
                    + [
                        now + max(0, row.charter_deadline_mono_ns - self.clock.monotonic_ns())
                        for row in (
                            [item[3] for item in self._queue]
                            + [
                                item.queued
                                for item in self._pending.values()
                                if not self._ordinary_native_pending(item)
                            ]
                        )
                        if (
                            row.original_call_window is not None
                            or isinstance(row.job.request, WorkCallRequestV2)
                            or (
                                isinstance(row.job.request, ManagementCallRequest)
                                and row.job.management is not None
                                and row.job.management.operation_horizon is not None
                            )
                        )
                        and row.charter_deadline_mono_ns is not None
                    ]
                    + [
                        now + max(0, row.intent.expires_mono_ns - self.clock.monotonic_ns())
                        for row in self._status_rows()
                        if row.phase not in {_StatusPhase.CANCELLING, _StatusPhase.UNKNOWN}
                    ]
                )
                ordinary_waits = [
                    cap - self.clock.monotonic_ns()
                    for pending in self._pending.values()
                    if self._ordinary_native_pending(pending)
                    and not pending.effect_closed
                    and (cap := self._ordinary_cap(pending)) is not None
                    and cap > self.clock.monotonic_ns()
                ]
                retry_now_mono = self.clock.monotonic_ns()
                waits = (
                    [
                        row[3].retry_mono_ns - retry_now_mono
                        for row in self._queue
                        if row[3].retry_mono_ns is not None
                        and row[3].retry_mono_ns > retry_now_mono
                    ]
                    + ordinary_waits
                    + ([max(0, min(deadlines) - now)] if deadlines else [])
                    + [
                        max(0, p.publication.expires_mono_ns - self.clock.monotonic_ns())
                        for p in self._pending.values()
                        if self._native_management_pending(p) and p.publication is not None
                    ]
                    + [
                        max(0, p.debit.call_window.expires_mono_ns - self.clock.monotonic_ns())
                        for p in self._pending.values()
                        if isinstance(p.debit, AiDispatchRecordV4)
                    ]
                )
                if waits:
                    try:
                        async with asyncio.timeout(min(waits) / NS_PER_S):
                            await self._wake.wait()
                    except TimeoutError:
                        pass
                else:
                    await self._wake.wait()
        except (JournalBrokenError, ValueError, RuntimeError, BaseExceptionGroup):
            self._fail_calls()

    def _ordinary_native_pending(self, pending: _Pending) -> bool:
        return (
            self._invocations is not None
            and isinstance(pending.debit, AiDispatchRecordV3)
            and pending.debit.coordinator_call_window is None
            and pending.debit.provider_id is not ProviderId.OLLAMA
        )

    def _ordinary_cap(self, pending: _Pending) -> int | None:
        if not isinstance(pending.debit, AiDispatchRecordV3) or self._invocations is None:
            return None
        binding = ordinary_native_binding(self.journal.replay(), pending.debit)
        if binding is None or self._invocations.work_window_lifetime(binding.window) == "UNKNOWN":
            return None
        timing = assess_owned_call_timing(
            binding.plan.original_deadline,
            pending.debit.dispatched,
            original_window=binding.window,
        )
        frame, publication = pending.invocation, pending.publication
        if (
            timing.deadline_mono_ns is None
            or not isinstance(frame, BrainInvocationV2)
            or frame.context.original_call_window is None
            or publication is None
        ):
            return None
        child = frame.context.original_call_window
        if (
            (child.issued_mono_ns, child.boot_id, child.time_namespace)
            != (
                binding.window.issued_mono_ns,
                binding.window.boot_id,
                binding.window.time_namespace,
            )
            or (publication.boot_id, publication.time_namespace)
            != (child.boot_id, child.time_namespace)
            or not child.issued_mono_ns <= publication.issued_mono_ns < publication.expires_mono_ns
        ):
            return None
        return min(
            timing.deadline_mono_ns,
            binding.window.expires_mono_ns,
            child.expires_mono_ns,
            publication.expires_mono_ns,
        )

    def _ordinary_completion_holds(self, pending: _Pending, native: BrainCallResult) -> bool:
        if not isinstance(pending.debit, AiDispatchRecordV3):
            return False
        completion, frame = native.native_completion, pending.invocation
        binding = ordinary_native_binding(self.journal.replay(), pending.debit)
        return (
            completion is not None
            and binding is not None
            and isinstance(frame, BrainInvocationV2)
            and frame.context == binding.invocation.context
            and frame.request == binding.plan.request
            and frame.context.start_nonce == pending.session.hello.start_nonce
            and frame.context.runner_uid == pending.session.peer_uid
            and frame.context.provider_id is pending.session.provider_id
            and completion.call_payload_sha256 == binding.invocation.call_payload_sha256
            and completion.call_payload_sha256 == sha256(raw_call_bytes(frame)).hexdigest()
        )

    def _expire(self, now: int) -> None:
        for key, pending in tuple(self._pending.items()):
            if self._ordinary_native_pending(pending):
                if not pending.effect_closed:
                    cap = self._ordinary_cap(pending)
                    if (
                        cap is None
                        or self.clock.monotonic_ns() >= cap
                        or pending.queued.future.done()
                    ):
                        pending.effect_closed = True
                        self._refuse(
                            pending.queued,
                            "DEADLINE_ELAPSED"
                            if cap is not None
                            else "ORIGINAL_CALL_WINDOW_UNAVAILABLE",
                        )
                        if self._canary_event is not None:
                            self._canary_event.set()
                # Logical expiry never retires the original physical borrower.
                continue
            refusal = "DEADLINE_ELAPSED" if now > pending.debit.deadline_utc_ns else None
            if isinstance(pending.debit, AiDispatchRecordV4):
                lifetime = (
                    self._invocations.work_window_lifetime(pending.debit.call_window)
                    if self._invocations is not None
                    else "UNKNOWN"
                )
                refusal = (
                    None
                    if lifetime == "LIVE"
                    else "DEADLINE_ELAPSED"
                    if lifetime == "EXPIRED"
                    else "WORK_CALL_WINDOW_REFUSED"
                )
            elif self._native_management_pending(pending):
                management = pending.queued.job.management
                lifetime = (
                    self._invocations.management_slot_lifetime(
                        management.operation_horizon, pending.publication
                    )
                    if self._invocations is not None
                    and pending.publication is not None
                    and management is not None
                    and management.operation_horizon is not None
                    else "UNKNOWN"
                )
                refusal = (
                    None
                    if lifetime == "LIVE"
                    else "DEADLINE_ELAPSED"
                    if lifetime == "EXPIRED"
                    else "MANAGEMENT_HORIZON_REFUSED"
                )
            else:
                try:
                    self._management_remaining(pending.queued.job)
                except RuntimeRefusedError as error:
                    refusal = error.code
            if refusal is not None:
                self._refuse(pending.queued, refusal)
                del self._pending[key]
                if self._canary_event is not None:
                    self._canary_event.set()

    def _receive_work(self, session: Session, result: WorkCallResultV2) -> CallReceipt | None:
        """Consume one authenticated WORK result against the retained original owner facts."""
        if self._sessions.get(session.provider_id) is not session:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._output_guard_owner()
        captured = self._invocations.capture_completion_clock() if self._invocations else None
        native = WorkCallResultV2.model_validate_json(result.model_dump_json())
        pending = self._pending.get(native.request_id)
        if (
            pending is None
            or pending.session is not session
            or not isinstance(pending.debit, AiDispatchRecordV4)
            or not isinstance(pending.invocation, WorkInvocationV2)
            or native.context != pending.invocation.context
            or (native.provider_id, native.account_id, native.model)
            != (session.provider_id, pending.debit.account_id, pending.debit.model_id)
            or native.cli_version != session.hello.cli_version
            or (native.model_reported is not None and native.model_reported != native.model)
            or native.started_utc_ns < pending.debit.at_utc_ns
        ):
            self.security(
                SecurityEventKind.FRAME_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            return None
        publication = pending.publication
        if captured is None or publication is None:
            self._refuse(pending.queued, "WORK_COMPLETION_RECEIPT_UNAVAILABLE")
            return None
        entries = self.journal.replay()
        invocations = [
            e
            for e in entries
            if isinstance(e.record, AiInvocationRecordV4)
            and e.record.request_id == native.request_id
        ]
        if (
            len(invocations) != 1
            or not isinstance(invocations[0].record, AiInvocationRecordV4)
            or invocations[0].record.context != native.context
            or publication.invocation_record_hash != invocations[0].record_hash
            or publication.dispatch_record_hash != self._debit_record_hash(pending.debit)
            or publication.call_payload_sha256 != invocations[0].record.call_payload_sha256
            or any(
                isinstance(e.record, AiCallRecordV5) and e.record.request_id == native.request_id
                for e in entries
            )
        ):
            raise RuntimeRefusedError("WORK_COMPLETION_LINEAGE_REFUSED")
        bracket, boot, namespace = captured
        receipt = ManagementCompletionReceiptV1(
            publication=publication,
            received=bracket,
            boot_id=boot,
            time_namespace=namespace,
            native_result_sha256=canonical_sha256(native.model_dump(mode="python")),
        )
        record, parsed = self._work_completion_record(
            pending.debit, invocations[0].record_hash, receipt, native, pending.check
        )
        return self._complete_call(pending, native, parsed, record)

    def _work_completion_record(
        self,
        debit: AiDispatchRecordV4,
        invocation_hash: str,
        receipt: ManagementCompletionReceiptV1,
        native: WorkCallResultV2,
        checker: OutputCheck | None,
    ) -> tuple[AiCallRecordV5, Parsed | Abstain]:
        """One raw-output guard and completion spelling for retained or audit-only closure."""
        unsafe = native.output_json is not None and self._output_has_secret(native.output_json)
        if unsafe:
            if native.output_sha256 is None:
                raise RuntimeRefusedError("WORK_NATIVE_OUTPUT_BINDING_REFUSED")
            completion: WorkCheckedCompletionV1 | WorkRefusedCompletionV1 = WorkRefusedCompletionV1(
                native_result_sha256=receipt.native_result_sha256,
                output_sha256=native.output_sha256,
                result_started_utc_ns=native.started_utc_ns,
                result_received_utc_ns=native.received_utc_ns,
            )
            parsed: Parsed | Abstain = Abstain(BrainReason.INVALID_OUTPUT, "SECRET_IN_OUTPUT")
        else:
            parsed = (
                checker.check_work_completion(native, receipt)
                if checker is not None
                else Abstain(
                    management_completion_time_reason(receipt) or BrainReason.STALE_RESPONSE,
                    "original WORK semantic context unavailable",
                )
            )
            answered = native.outcome is CallOutcome.OK
            completion = WorkCheckedCompletionV1(
                result=native,
                check=CheckStatus.NOT_CHECKED
                if not answered
                else CheckStatus.PARSED
                if isinstance(parsed, Parsed)
                else CheckStatus.ABSTAIN,
                check_reason=parsed.reason if isinstance(parsed, Abstain) and answered else None,
                check_message=parsed.message if isinstance(parsed, Abstain) and answered else None,
            )
        record = AiCallRecordV5(
            at_utc_ns=receipt.received.host_utc_ns,
            request_id=native.request_id,
            dispatch_record_hash=receipt.publication.dispatch_record_hash,
            dispatch=debit,
            invocation_record_hash=invocation_hash,
            completion_receipt=receipt,
            completion=completion,
        )
        return record, parsed

    def _ordinary_checked_result(
        self, pending: _Pending, native: BrainCallResult, received: ExchangeTimingV1
    ) -> Parsed | Abstain | None:
        cap = self._ordinary_cap(pending)
        late = (
            pending.effect_closed
            or pending.queued.future.done()
            or (cap is not None and self.clock.monotonic_ns() >= cap)
        )
        if late or cap is None:
            return (
                Abstain(
                    BrainReason.LATE if late else BrainReason.STALE_RESPONSE,
                    "Original ordinary call no longer has semantic authority",
                )
                if native.outcome is CallOutcome.OK
                else Abstain(
                    native.reason or BrainReason.CLI_ERROR, native.detail_code or "native_abstain"
                )
            )
        if not isinstance(pending.debit, AiDispatchRecordV3) or pending.check is None:
            return Abstain(BrainReason.STALE_RESPONSE, "Original ordinary checker unavailable")
        binding = ordinary_native_binding(self.journal.replay(), pending.debit)
        if binding is None:
            return Abstain(BrainReason.STALE_RESPONSE, "Original ordinary scope unavailable")
        return pending.check.check_ordinary_completion(
            native,
            original=binding.plan.original_deadline,
            dispatched=pending.debit.dispatched,
            received=received,
            window=binding.window,
        )

    def receive(self, session: Session, result: BrainCallResult) -> CallReceipt | None:
        if isinstance(result, WorkCallResultV2):
            return self._receive_work(session, result)
        if (
            self._sessions.get(session.provider_id) is not session
            or type(result) is not BrainCallResult
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._output_guard_owner()
        capturing = self._pending.get(result.request_id)
        receipt_prefix = self.journal.tip
        captured = (
            self._invocations.capture_completion_clock()
            if self._invocations is not None and capturing is not None
            else None
        )
        clock_observation = None
        if captured is not None:
            reading, boot, namespace = captured
            clock_observation = RecordedClockObservationV1(
                monotonic_before_ns=reading.monotonic_before_ns,
                host_utc_ns=reading.host_utc_ns,
                monotonic_after_ns=reading.monotonic_after_ns,
                boot_id=boot,
                time_namespace=namespace,
                prefix_hash=receipt_prefix,
            )
        received = self.observe_timing()
        native = BrainCallResult.model_validate(
            result.model_dump(mode="python", warnings="error"), strict=True
        )
        pending = self._pending.get(native.request_id)
        if (
            pending is None
            or pending.session is not session
            or isinstance(pending.debit, AiDispatchRecordV4)
            or (native.provider_id, native.account_id, native.model)
            != (session.provider_id, pending.debit.account_id, pending.debit.model_id)
        ):
            self.security(
                SecurityEventKind.UNSOLICITED_RESULT,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            return None
        ordinary = self._ordinary_native_pending(pending)
        if ordinary and not self._ordinary_completion_holds(pending, native):
            pending.unproven_result_sha256 = canonical_sha256(native.model_dump(mode="python"))
            pending.effect_closed = True
            self._refuse(pending.queued, "NATIVE_RETIREMENT_UNCONFIRMED")
            return None
        core_received_utc_ns = self.clock.now_utc_ns()
        completion_receipt = None
        if self._native_management_pending(pending) and pending.publication is not None:
            prefix = self._management_completion_prefix(native.request_id)
            if prefix is not None:
                completion_receipt = self._receipt_from_capture(
                    prefix, pending.publication, captured, native
                )
                if completion_receipt is not None:
                    core_received_utc_ns = completion_receipt.received.host_utc_ns
        if (
            native.cli_version != session.hello.cli_version
            or (
                native.model_reported is not None
                and native.model_reported != pending.debit.model_id
            )
            or (not ordinary and native.started_utc_ns < pending.debit.at_utc_ns)
            or (
                not ordinary
                and completion_receipt is None
                and native.received_utc_ns > core_received_utc_ns
            )
        ):
            self.security(
                SecurityEventKind.FRAME_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            self._canaries.discard((native.provider_id, native.account_id, native.model))
            return None
        if (
            native.output_json is not None
            and native.output_sha256 is not None
            and self._output_has_secret(native.output_json)
        ):
            refused = AiCallRecordV4(
                at_utc_ns=self.clock.now_utc_ns(),
                request_id=pending.debit.request_id,
                dispatch_record_hash=self._debit_record_hash(pending.debit),
                dispatch=pending.debit,
                core_received_utc_ns=core_received_utc_ns,
                received=received,
                result_started_utc_ns=native.started_utc_ns,
                result_received_utc_ns=native.received_utc_ns,
                output_sha256=native.output_sha256,
                native_result_sha256=canonical_sha256(native.model_dump(mode="python")),
                completion_receipt=completion_receipt,
                native_completion=native.native_completion if ordinary else None,
            )
            return self._complete_call(
                pending, native, Abstain(BrainReason.INVALID_OUTPUT, "SECRET_IN_OUTPUT"), refused
            )
        parsed = (
            self._ordinary_checked_result(pending, native, received)
            if ordinary
            else self._timed_answer(
                pending, self._checked_result(pending, native, completion_receipt), received
            )
        )
        answered = (
            native.outcome is CallOutcome.OK and pending.debit.purpose is CallPurpose.DECISION
        )
        check = (
            CheckStatus.NOT_CHECKED
            if not answered
            else CheckStatus.PARSED
            if type(parsed) is Parsed
            else CheckStatus.ABSTAIN
        )
        reason = parsed.reason if type(parsed) is Abstain and answered else None
        message = parsed.message if type(parsed) is Abstain and answered else None
        debit = pending.debit
        record_type = (
            AiCallRecordV2
            if isinstance(debit, AiDispatchRecordV2)
            else AiCallRecordV3
            if isinstance(debit, AiDispatchRecordV3)
            else AiCallRecord
        )
        management_fields = (
            {
                "scope_kind": "MANAGEMENT",
                "scope": debit.scope,
                "completion_receipt": completion_receipt,
            }
            if isinstance(debit, AiDispatchRecordV2)
            else {}
        )
        timing_fields = (
            {"dispatch_record_hash": self._debit_record_hash(debit), "received": received}
            if isinstance(debit, AiDispatchRecordV3)
            else {}
        )
        record = record_type.model_validate(
            {
                **management_fields,
                **timing_fields,
                "at_utc_ns": (
                    self.clock.now_utc_ns()
                    if clock_observation is None
                    else clock_observation.host_utc_ns
                ),
                "clock_observation": clock_observation,
                "request_id": debit.request_id,
                "cycle_id": debit.cycle_id,
                "episode_id": debit.episode_id,
                "symbol": debit.symbol,
                "role": debit.role,
                "purpose": debit.purpose,
                "round_no": debit.round_no,
                "attempt": debit.attempt,
                "output_schema_id": debit.output_schema_id,
                "pack_sha256": debit.pack_sha256,
                "pack_ref": debit.pack_ref,
                "prompt_sha256": debit.prompt_sha256,
                "deadline_utc_ns": debit.deadline_utc_ns,
                "result": native,
                "check": check,
                "check_reason": reason,
                "check_message": message,
            },
            strict=True,
        )
        return self._complete_call(pending, native, parsed, record)

    def _probe(
        self,
        pending: _Pending,
        result: BrainCallResult,
        *,
        clock_observation: RecordedClockObservationV1 | None = None,
    ) -> bool:
        good = False
        if (
            result.outcome is CallOutcome.OK
            and result.output_json is not None
            and result.received_utc_ns <= pending.debit.deadline_utc_ns
            and self.clock.now_utc_ns() <= pending.debit.deadline_utc_ns
        ):
            try:
                answer = loads_strict(result.output_json.encode())
                good = (
                    type(answer) is dict
                    and set(answer) == {"ok", "echo"}
                    and answer["ok"] is True
                    and answer["echo"] == pending.queued.job.probe_echo
                )
            except ValueError:
                good = False
        if good and self._probe_current(pending):
            if pending.debit.context_generation > 0:
                # Only a canary in an activation's context admits DECISION calls.
                self._canaries.add((result.provider_id, result.account_id, result.model))
            self._transition(result, ProviderBookState.OK, clock_observation=clock_observation)
            return True
        return False

    def _transition(
        self,
        result: BrainCallResult,
        state: ProviderBookState,
        *,
        until: int | None = None,
        disabled: DisabledReason | None = None,
        faults: int = 0,
        clock_observation: RecordedClockObservationV1 | None = None,
    ) -> None:
        self._set_state(
            result.provider_id,
            result.account_id,
            state,
            until=until,
            disabled=disabled,
            cause=result.reason,
            faults=faults,
            clock_observation=clock_observation,
        )

    def _set_state(  # noqa: PLR0913 -- Original transition data plus its original received observation.
        self,
        provider: ProviderId,
        account: str,
        state: ProviderBookState,
        *,
        until: int | None = None,
        disabled: DisabledReason | None = None,
        cause: BrainReason | None = None,
        faults: int = 0,
        clock_observation: RecordedClockObservationV1 | None = None,
    ) -> None:
        """One PROVIDER_STATE record per TRANSITION, never one per failure or admin repeat."""
        self.book.rebuild()
        old = self.book.state_record(provider, account)
        if old is not None and old.state is state:
            return
        if clock_observation is None and until is None:
            # A previously computed expiry without its original event point
            # cannot acquire a later bracket and a shorter relative cooldown.
            clock_observation = self.capture_clock_observation()
        self.journal.append(
            ProviderStateRecord(
                at_utc_ns=(
                    self.clock.now_utc_ns()
                    if clock_observation is None
                    else clock_observation.host_utc_ns
                ),
                clock_observation=clock_observation,
                provider_id=provider,
                account_id=account,
                previous=None if old is None else old.state,
                state=state,
                until_utc_ns=until,
                disabled_reason=disabled,
                cause=cause,
                consecutive_faults=faults,
            )
        )
        self.book.rebuild()

    def _state(
        self,
        result: BrainCallResult,
        *,
        clock_observation: RecordedClockObservationV1 | None = None,
    ) -> None:
        reason = result.reason
        if reason is None:
            return
        effect = reason.state_effect
        if effect is StateEffect.QUOTA:
            self._transition(
                result,
                ProviderBookState.QUOTA,
                until=result.quota_until_utc_ns,
                clock_observation=clock_observation,
            )
        elif effect is StateEffect.SIGN_IN_NEEDED:
            self._transition(
                result, ProviderBookState.SIGN_IN_NEEDED, clock_observation=clock_observation
            )
        elif effect is StateEffect.DISABLE:
            disabled = {
                BrainReason.ACCOUNT_BLOCKED: DisabledReason.BLOCKED,
                BrainReason.LOCKDOWN_VIOLATION: DisabledReason.LOCKDOWN,
                BrainReason.VERSION_MISMATCH: DisabledReason.VERSION,
                BrainReason.AUTH_METHOD_REFUSED: DisabledReason.AUTH_METHOD,
            }.get(reason, DisabledReason.POLICY)
            self._transition(
                result,
                ProviderBookState.DISABLED,
                disabled=disabled,
                clock_observation=clock_observation,
            )
        elif effect is StateEffect.FAULT:
            faults = 0
            for entry in reversed(self.journal.replay()):
                row = entry.record
                if isinstance(row, AiCallRecordV4) and (
                    row.dispatch.provider_id,
                    row.dispatch.account_id,
                ) == (result.provider_id, result.account_id):
                    # A V4 completion received native OK text. Its Core refusal
                    # cannot join separated CLI faults into a consecutive streak.
                    break
                if isinstance(row, (AiCallRecord, AiCallRecordV2, AiCallRecordV3)) and (
                    row.result.provider_id,
                    row.result.account_id,
                ) == (result.provider_id, result.account_id):
                    if (
                        row.result.reason is None
                        or row.result.reason.state_effect is not StateEffect.FAULT
                    ):
                        break
                    faults += 1
            if faults >= _FAULT_TRIP:
                self._transition(
                    result,
                    ProviderBookState.ERROR,
                    until=(
                        self.clock.now_utc_ns()
                        if clock_observation is None
                        else clock_observation.host_utc_ns
                    )
                    + min(3600, 900 * 2 ** min(2, faults - _FAULT_TRIP)) * NS_PER_S,
                    faults=faults,
                    clock_observation=clock_observation,
                )
        if effect is not StateEffect.NONE:
            self._canaries.discard((result.provider_id, result.account_id, result.model))

    async def cancel(self, request_id: str) -> None:
        admitting = self._admitting
        if admitting is not None and admitting.queued.job.request.request_id == request_id:
            admitting.retiring = True
            self._refuse(admitting.queued, "CANCEL_REQUESTED")
            self._cancel_read(admitting)
            try:
                await self._join_cleanup(admitting.read_task, allow_cancelled=True)
            finally:
                self._wake.set()
            return
        pending = self._pending.get(request_id)
        if pending is not None:
            if self._ordinary_native_pending(pending):
                # Seal semantic effects before transport yields to an actual reply.
                pending.effect_closed = True
                self._refuse(pending.queued, "CANCEL_REQUESTED")
            if isinstance(pending.debit, AiDispatchRecordV4):
                if not isinstance(pending.invocation, WorkInvocationV2):
                    raise RuntimeRefusedError("WORK_INVOCATION_UNAVAILABLE")
                await self._send(
                    pending.session,
                    LinkFrame(
                        LinkVerb.WORK_CANCEL_V2,
                        WorkCallCancelV2(
                            request_id=request_id,
                            declaration_record_hash=pending.debit.declaration_record_hash,
                            call_id=pending.invocation.context.call_id,
                        ),
                    ),
                )
                self._refuse(pending.queued, "CANCEL_REQUESTED")
                self._wake.set()
                return
            await self._send(
                pending.session, LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=request_id))
            )
            self._refuse(pending.queued, "CANCEL_REQUESTED")
        else:
            for row in self._queue:
                if row[3].job.request.request_id == request_id:
                    self._refuse(row[3], "CANCEL_REQUESTED")
                    row[3].future.cancel()
        self._wake.set()

    async def close(self) -> None:
        if self._closing_task is None:
            for pending in self._pending.values():
                if self._ordinary_native_pending(pending):
                    pending.effect_closed = True
                    self._refuse(pending.queued, "CORE_STOPPED")
            current_error: BaseException | None = None
            try:
                self._revoke_all_current_statuses()
            except BaseException as error:  # noqa: BLE001 -- Preserve the original synchronous shutdown prefix.
                current_error = error
            retirement_errors = self._retire_account_operations()
            self._closed = True
            self._wake.set()
            self._closing_task = asyncio.create_task(
                self._finish_close(current_error, retirement_errors)
            )
        closing = self._closing_task
        await self._join_cleanup(closing)

    def bind_order_decision_consumer(self, consumer: Callable[[AiCallRecord], None]) -> None:
        """Composition-owned non-LIVE journal consumer, not a TOOL or runner verb."""
        if self._order_decision_consumer is not None:
            raise RuntimeRefusedError("ORDER_DECISION_CONSUMER_ALREADY_BOUND")
        self._order_decision_consumer = consumer

    def bind_decision_consumer(self, consumer: Callable[[JournalEntry], None]) -> None:
        """Bind the same composition-owned observer of actual durable decisions."""
        if self._decision_consumer is not None:
            raise RuntimeRefusedError("DECISION_CONSUMER_ALREADY_BOUND")
        self._decision_consumer = consumer

    def decision_published(self, entry: JournalEntry) -> None:
        """Notify only after append; the entry supplies no new order authority."""
        if self._decision_consumer is not None:
            self._decision_consumer(entry)

    def bind_charter_reader(self, reader: CharterDigestReader) -> None:
        """Bind the actual async Core reader before this owner begins activity."""
        if (
            self._charter_reader is not None
            or not callable(getattr(reader, "charter_digest", None))
            or self._task is not None
            or self._sessions
            or self._queue
            or self._pending
            or self._closed
        ):
            raise RuntimeRefusedError("CHARTER_OWNER_BINDING_REFUSED")
        self._charter_reader = reader

    def bind_current_status_owner(self, owner: CurrentStatusOwnerPort) -> None:
        """Bind the same journal/clock owner before any tasks or sessions."""
        if (
            self._current_status_owner is not None
            or self._sessions
            or self._queue
            or self._task is not None
            or self._closed
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        if owner.clock is not self.clock or owner.journal is not self.journal:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        owner.check_binding()
        self._current_status_owner = owner

    def _current_owner(self) -> CurrentStatusOwnerPort:
        owner = self._current_status_owner
        if owner is None:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        owner.check_binding()
        return owner

    def _prune_current_status_proofs(self) -> None:
        owner = self._current_status_owner
        if owner is None:
            return
        owner.prune_retired()

    def current_status_proof_retained(self, intent: CurrentStatusIntent) -> bool:
        """Pure native ownership census; uncertainty always retains the proof."""
        if type(intent) is not CurrentStatusIntent:
            raise RuntimeRefusedError("CURRENT_STATUS_OWNER_REQUIRED")
        intent.__post_init__()
        if (
            intent.operation_id in self._current_status_pending
            or intent.operation_id in self._current_status_exchanges
        ):
            return True
        completed = self._status_completed.get((intent.provider_id, intent.account_id))
        if completed is None or type(completed) is _CompletedStatus:
            return False
        if type(completed) is _CurrentCompletedStatus:
            return completed.intent is intent
        return True

    def current_status_idle(self, session: Session) -> bool:
        if self.runner_session(session.provider_id) is not session:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._installation_check(session.provider_id)
        try:
            self.check_account_operation_idle(session.provider_id)
        except AccountOperationHeldError:
            return False
        return not (
            self._status_busy(session.provider_id)
            or any(row.session.provider_id is session.provider_id for row in self._pending.values())
            or any(
                view.provider_id is session.provider_id and view.state not in SIGNIN_FINAL_STATES
                for view in self._signins.values()
            )
        )

    def admit_current_status(
        self, owner: CurrentStatusOwnerPort, session: Session, intent: CurrentStatusIntent
    ) -> None:
        if (
            self._current_owner() is not owner
            or not self.current_status_idle(session)
            or type(intent) is not CurrentStatusIntent
        ):
            raise RuntimeRefusedError("CURRENT_STATUS_ADMISSION_REFUSED")
        intent.__post_init__()
        if intent.operation_id in self._current_status_pending or (
            intent.provider_id,
            intent.start_nonce,
        ) != (session.provider_id, session.hello.start_nonce):
            raise RuntimeRefusedError("CURRENT_STATUS_ADMISSION_REFUSED")
        owner.check_intent(session, intent)
        issued_utc_ns = self.clock.now_utc_ns()
        if type(issued_utc_ns) is not int or not 0 <= issued_utc_ns <= MAX_INT64:
            raise RuntimeRefusedError("CURRENT_STATUS_CLOCK_REFUSED")
        row = _CurrentStatusExchange(session, intent, issued_utc_ns)
        self._current_status_pending[intent.operation_id] = (session, intent)
        self._current_status_exchanges[intent.operation_id] = row
        self._drop_status_receipts(session.provider_id)
        self._canaries = {row for row in self._canaries if row[0] is not session.provider_id}
        self._relay(
            session,
            LinkFrame(
                LinkVerb.ACCOUNT_CHECK,
                AccountStatusCheckV2(
                    operation_version=2,
                    account_id=intent.account_id,
                    operation_id=intent.operation_id,
                    context_sha256=intent.context_sha256,
                ),
            ),
        )

    def current_status_denied(
        self, provider: ProviderId, start_nonce: str, check: AccountStatusCheckV2
    ) -> CurrentStatusIntent | None:
        """Deny only an original revoked/unknown operation, never assert cleanup."""
        if (
            type(provider) is not ProviderId
            or type(start_nonce) is not str
            or type(check) is not AccountStatusCheckV2
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        native = AccountStatusCheckV2.model_validate(
            {name: getattr(check, name) for name in AccountStatusCheckV2.model_fields}, strict=True
        )
        self._current_owner()
        session = self._sessions.get(provider)
        if session is None:
            return None
        if (
            type(session) is not Session
            or type(session.peer_uid) is not int
            or session.peer_uid != RUNNER_UID_OF[provider]
            or session.provider_id is not provider
            or type(session.hello) is not RunnerHello
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        hello = RunnerHello.model_validate(
            {name: getattr(session.hello, name) for name in RunnerHello.model_fields}, strict=True
        )
        if hello.provider_id is not provider or hello.start_nonce != start_nonce:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        pending: object = self._current_status_pending.get(native.operation_id)
        row = self._current_status_exchanges.get(native.operation_id)
        if pending is None and row is None:
            return None
        if type(pending) is not tuple or len(pending) != _STATUS_PENDING_FIELDS:
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        pending_session, intent = pending
        if (
            type(row) is not _CurrentStatusExchange
            or pending_session is not session
            or row.session is not session
            or type(intent) is not CurrentStatusIntent
            or row.intent is not intent
            or type(row.phase) is not _StatusPhase
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        intent.__post_init__()
        if (
            intent.provider_id,
            intent.account_id,
            intent.operation_id,
            intent.context_sha256,
            intent.start_nonce,
        ) != (
            provider,
            native.account_id,
            native.operation_id,
            native.context_sha256,
            hello.start_nonce,
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        if row.phase in {_StatusPhase.CANCELLING, _StatusPhase.UNKNOWN}:
            return intent
        return None

    def pending_current_status(
        self, session: Session, operation_id: str
    ) -> CurrentStatusIntent | None:
        if self.runner_session(session.provider_id) is not session:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        pending = self._current_status_pending.get(operation_id)
        if pending is None:
            return None
        row = self._current_status_exchanges.get(operation_id)
        if (
            pending[0] is not session
            or row is None
            or row.session is not session
            or row.intent is not pending[1]
            or row.phase in {_StatusPhase.CANCELLING, _StatusPhase.UNKNOWN}
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        intent = pending[1]
        now = self.clock.monotonic_ns()
        if type(now) is not int or not intent.issued_mono_ns <= now < intent.expires_mono_ns:
            self._revoke_current_status(operation_id)
            raise RuntimeRefusedError("STATUS_CONTEXT_EXPIRED")
        self._installation_check(session.provider_id)
        self._current_owner().check_intent(session, intent)
        if (
            self._current_status_pending.get(operation_id) is not pending
            or self.runner_session(session.provider_id) is not session
        ):
            raise RuntimeRefusedError("STATUS_SESSION_REFUSED")
        return intent

    def _current_still_queued(self, row: _CurrentStatusExchange) -> bool:
        return any(
            session is row.session
            and frame.verb is LinkVerb.ACCOUNT_CHECK
            and type(frame.body) is AccountStatusCheckV2
            and frame.body.operation_id == row.intent.operation_id
            for session, frame in self._outbox
        )

    def _retire_current_permit(self, row: _CurrentStatusExchange, *, completed: bool) -> None:
        try:
            self._current_owner().retire_intent(row.intent, completed=completed)
        except BaseException:
            self._status_context_failed = self._broken = True
            raise
        self._current_status_pending.pop(row.intent.operation_id, None)
        self._current_status_exchanges.pop(row.intent.operation_id, None)
        if not completed:
            self._prune_current_status_proofs()
        self._wake.set()

    def _revoke_current_status(self, operation_id: str) -> None:
        row = self._current_status_exchanges.get(operation_id)
        if row is None:
            return
        self._drop_status_receipts(row.session.provider_id, row.intent.account_id)
        if row.phase is _StatusPhase.QUEUED and self._current_still_queued(row):
            self._retire_current_permit(row, completed=False)
            self._outbox = deque(
                (session, frame)
                for session, frame in self._outbox
                if not (
                    session is row.session
                    and type(frame.body) is AccountStatusCheckV2
                    and frame.body.operation_id == operation_id
                )
            )
        elif row.phase is not _StatusPhase.UNKNOWN:
            # No SID/cancel ABI for this family: retain physical debt until an actual report.
            row.phase = _StatusPhase.CANCELLING
        self._wake.set()

    def revoke_current_statuses(self, provider: ProviderId, account: str | None = None) -> None:
        for operation_id, row in tuple(self._current_status_exchanges.items()):
            if row.session.provider_id is provider and (
                account is None or row.intent.account_id == account
            ):
                self._revoke_current_status(operation_id)

    def account_current_status(self, session: Session, report: AccountStatusReportV2) -> None:
        if (
            type(session) is not Session
            or self._sessions.get(session.provider_id) is not session
            or type(report) is not AccountStatusReportV2
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        native = AccountStatusReportV2.model_validate(
            {name: getattr(report, name) for name in AccountStatusReportV2.model_fields},
            strict=True,
        )
        row = self._current_status_exchanges.get(native.operation_id)
        now = self.clock.now_utc_ns()
        if (
            row is None
            or row.session is not session
            or row.phase is _StatusPhase.QUEUED
            or (
                native.provider_id,
                native.account_id,
                native.context_sha256,
                native.cli_version,
                native.tree_sha256,
            )
            != (
                session.provider_id,
                row.intent.account_id,
                row.intent.context_sha256,
                session.hello.cli_version,
                session.hello.tree_sha256,
            )
            or type(now) is not int
            or not row.issued_utc_ns <= native.observed_utc_ns <= now
        ):
            raise RuntimeRefusedError("STATUS_REPORT_REFUSED")
        admissible = row.phase in {_StatusPhase.SENDING, _StatusPhase.SENT}
        if admissible:
            try:
                admissible = self.pending_current_status(session, native.operation_id) is row.intent
            except RuntimeRefusedError:
                admissible = False
        positive = admissible and self._positive_status(native)
        # The actual native report follows terminal+EOF/sealed output+cleanup.
        # Correlated late/negative reports retire debt only, even after revocation.
        self._retire_current_permit(row, completed=positive)
        if positive:
            self._current_owner().check_completed(session, row.intent)
            self._status_completed[(session.provider_id, native.account_id)] = (
                _CurrentCompletedStatus(session, row.intent, native)
            )
            self._reports[session.provider_id] = ProviderStatusReport.model_validate(
                {name: getattr(native, name) for name in ProviderStatusReport.model_fields},
                strict=True,
            )
            self._prune_current_status_proofs()
            if self._canary_event is not None:
                self._canary_event.set()

    def _completed_current_status(
        self, session: Session, account: str, row: _CurrentCompletedStatus
    ) -> AccountStatusReportV2:
        if (
            type(row) is not _CurrentCompletedStatus
            or row.session is not session
            or self.runner_session(session.provider_id) is not session
        ):
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        native = AccountStatusReportV2.model_validate(
            {name: getattr(row.report, name) for name in AccountStatusReportV2.model_fields},
            strict=True,
        )
        if (
            native.provider_id,
            native.account_id,
            native.operation_id,
            native.context_sha256,
            native.cli_version,
            native.tree_sha256,
        ) != (
            session.provider_id,
            account,
            row.intent.operation_id,
            row.intent.context_sha256,
            session.hello.cli_version,
            session.hello.tree_sha256,
        ) or not self._positive_status(native):
            raise RuntimeRefusedError("SIGNED_IN_CONTEXT_REQUIRED")
        self._current_owner().check_completed(session, row.intent)
        return native

    async def _flush_current_status(self, session: Session, frame: LinkFrame) -> None:
        if type(frame.body) is not AccountStatusCheckV2:
            raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
        row = self._current_status_exchanges.get(frame.body.operation_id)
        if row is None or row.session is not session or row.phase is not _StatusPhase.QUEUED:
            return
        try:
            current = self.pending_current_status(session, row.intent.operation_id) is row.intent
        except RuntimeRefusedError:
            current = False
        if not current:
            # Already popped: it is nevertheless proven unsent until _send starts.
            self._retire_current_permit(row, completed=False)
            return
        row.phase = _StatusPhase.SENDING
        try:
            await self._send(session, frame)
        except BaseException:
            row.phase = _StatusPhase.UNKNOWN
            self._broken = True
            raise
        if row.phase is _StatusPhase.SENDING:
            row.phase = _StatusPhase.SENT

    def _status_rows(self) -> tuple[_StatusExchange | _CurrentStatusExchange, ...]:
        return (*self._status_exchanges.values(), *self._current_status_exchanges.values())

    def _revoke_all_current_statuses(self) -> None:
        primary: BaseException | None = None
        for operation_id in tuple(self._current_status_pending):
            try:
                self._revoke_current_status(operation_id)
            except BaseException as error:  # noqa: BLE001 -- Attempt every owned row; raise the original primary after collection.
                if primary is None:
                    primary = error
                else:
                    primary.add_note("CURRENT_STATUS_RETIRE_SECONDARY:" + type(error).__name__)
        if primary is not None:
            raise primary

    def _ordinary_admission(
        self, debit: AiDispatchRecordV3, entries: tuple[JournalEntry, ...]
    ) -> SlotLifetime:
        if self._invocations is None:
            return "LEGACY_UTC"
        plans = [
            e.record
            for e in entries
            if e.record_hash == debit.planned_record_hash
            and isinstance(e.record, AiCallPlannedRecord)
        ]
        if len(plans) != 1:
            return "UNKNOWN"
        plan = plans[0]
        if (
            plan.provider_id,
            plan.request.request_id,
            plan.request.account_id,
            plan.request.model_id,
            plan.request.role,
            plan.request.deadline_utc_ns,
            plan.episode_id,
            plan.symbol,
            plan.round_no,
            plan.attempt,
            canonical_sha256((plan.request.system_text, plan.request.user_text)),
        ) != (
            debit.provider_id,
            debit.request_id,
            debit.account_id,
            debit.model_id,
            debit.role,
            debit.deadline_utc_ns,
            debit.episode_id,
            debit.symbol,
            debit.round_no,
            debit.attempt,
            debit.prompt_sha256,
        ):
            return "UNKNOWN"
        try:
            window = _saved_plan_window(entries, plan)
            self._ordinary_remaining(plan, window)
            timing = assess_owned_call_timing(
                plan.original_deadline, debit.dispatched, original_window=window
            )
        except (ValueError, RuntimeRefusedError):
            return "UNKNOWN"
        return "LIVE" if timing.state is CallTimingState.IN_WINDOW else "UNKNOWN"

    def _ordinary_budget_clock(
        self, debit: AiDispatchRecordV3, entries: tuple[JournalEntry, ...]
    ) -> RecordedClockObservationV1 | None:
        if self._ordinary_admission(debit, entries) != "LIVE":
            return None
        plans = [
            e.record
            for e in entries
            if e.record_hash == debit.planned_record_hash
            and isinstance(e.record, AiCallPlannedRecord)
        ]
        if len(plans) != 1:
            return None
        try:
            window = _saved_plan_window(entries, plans[0])
            cap = self._original_cap(plans[0], window)
            observed = self.capture_clock_observation()
            if (
                observed is None
                or observed.prefix_hash != (entries[-1].record_hash if entries else GENESIS_HASH)
                or (observed.boot_id, observed.time_namespace)
                != (window.boot_id, window.time_namespace)
                or debit.dispatched.observation is None
                or observed.monotonic_before_ns < debit.dispatched.observation.monotonic_ns
                or observed.monotonic_after_ns >= cap
            ):
                return None
        except (RuntimeRefusedError, ValueError):
            return None
        return observed

    def _management_slot_lifetime(  # noqa: PLR0911 -- Closed WORK lifetime precedes the unchanged legacy/management proof branches.
        self, debit: NativeAiDispatch, entries: tuple[JournalEntry, ...]
    ) -> SlotLifetime:
        """Keep the existing unfinished debit; missing RAM cannot prove retirement."""
        if isinstance(debit, AiDispatchRecordV4) or (
            isinstance(debit, AiDispatchRecordV3) and debit.coordinator_call_window is not None
        ):
            window = (
                debit.call_window
                if isinstance(debit, AiDispatchRecordV4)
                else debit.coordinator_call_window
            )
            if window is None:
                return "UNKNOWN"
            return (
                self._invocations.work_window_lifetime(window)
                if self._invocations is not None
                else "UNKNOWN"
            )
        if isinstance(debit, AiDispatchRecordV3):
            return self._ordinary_admission(debit, entries)
        if not isinstance(debit, AiDispatchRecordV2):
            return "LEGACY_UTC"
        originals = [
            e
            for e in entries
            if isinstance(e.record, ManagementReviewRecord)
            and e.record.request_id == debit.request_id
        ]
        if len(originals) != 1:
            return "UNKNOWN"
        original = originals[0].record
        if (
            not isinstance(original, ManagementReviewRecord)
            or original.scope != debit.scope
            or original.provider_id is not debit.provider_id
            or original.account_id != debit.account_id
            or original.model_id != debit.model_id
            or original.attempt != debit.attempt
        ):
            return "UNKNOWN"
        horizon = (
            original.operation_horizon if isinstance(original, ManagementReviewRecordV2) else None
        )
        if horizon is None:
            return "LEGACY_UTC"
        publication = None
        pending = self._pending.get(debit.request_id)
        if pending is not None and pending.publication is not None:
            frame, publication = pending.invocation, pending.publication
            dispatches = [e for e in entries if e.record == debit]
            invocations = [
                e
                for e in entries
                if isinstance(e.record, AiInvocationRecordV3)
                and e.record.request_id == debit.request_id
            ]
            if (
                frame is None
                or pending.debit != debit
                or len(dispatches) != 1
                or len(invocations) != 1
                or frame.request.request_id != debit.request_id
                or frame.context.scope_record_hash != originals[0].record_hash
                or frame.context.request_sha256 != original.request_sha256
                or frame.context.dispatch_record_hash != dispatches[0].record_hash
                or publication.dispatch_record_hash != dispatches[0].record_hash
                or publication.invocation_record_hash != invocations[0].record_hash
                or not isinstance(invocations[0].record, AiInvocationRecordV3)
                or invocations[0].record.context != frame.context
            ):
                return "UNKNOWN"
        # Without the actual export after restart, H is only a conservative
        # occupation upper bound. It never recreates a call cap or effect authority.
        return (
            self._invocations.management_slot_lifetime(horizon, publication)
            if self._invocations is not None
            else "UNKNOWN"
        )

    def bind_canary_event(self, event: asyncio.Event) -> None:
        """Bind a Core wake only; the consumer must acquire its own native facts."""
        if type(event) is not asyncio.Event or self._canary_event is not None or self._closed:
            raise RuntimeRefusedError("CANARY_NOTIFICATION_OWNER_REQUIRED")
        self._canary_event = event

    def management_review_submission(self, request_id: str) -> JournalEntry | None:
        """Read one durable original request, without admission or delivery authority.

        Expiry/restart cannot renew the retained scope or operation horizon.
        A broken or closed journal refuses through its existing replay owner.
        """
        originals = [
            entry
            for entry in self.journal.replay()
            if isinstance(entry.record, ManagementReviewRecord)
            and entry.record.request_id == request_id
        ]
        if len(originals) > 1:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        return originals[0] if originals else None

    def bind_timing_observer(self, observer: Callable[[], OwnedExchangeObservation]) -> None:
        """Retain the existing owned clock's observation port before activity."""
        if (
            self._timing_observer is not None
            or self._task is not None
            or self._queue
            or self._pending
            or self._closed
        ):
            raise RuntimeRefusedError("TIMING_OWNER_BINDING_REFUSED")
        self._timing_observer = observer

    def observe_timing(self) -> ExchangeTimingV1:
        """Capture once at this boundary; absent facts never become a host fallback."""
        if self._timing_observer is None:
            return ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
        try:
            return ExchangeTimingV1.from_owned(self._timing_observer())
        except (OSError, RuntimeError):
            return ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")

    @staticmethod
    def _management_security_completed(
        completed: list[JournalEntry],
        request: ManagementCallRequest,
        entries: tuple[JournalEntry, ...],
    ) -> bool:
        if not any(isinstance(entry.record, AiCallRecordV4) for entry in completed):
            return False
        if len(completed) != 1:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        call = completed[0].record
        if (
            not isinstance(call, AiCallRecordV4)
            or not isinstance(call.dispatch, AiDispatchRecordV2)
            or call.dispatch.scope != request.scope
            or not any(
                entry.record_hash == call.dispatch_record_hash and entry.record == call.dispatch
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        return True

    def _complete_call(
        self,
        pending: _Pending,
        native: BrainCallResult,
        parsed: Parsed | Abstain | None,
        record: NativeAiCall,
    ) -> CallReceipt:
        clock_observation = (
            record.clock_observation
            if isinstance(record, (AiCallRecord, AiCallRecordV2, AiCallRecordV3))
            else None
        )
        entry = self.journal.append(record)
        refused = isinstance(record, AiCallRecordV4) or (
            isinstance(record, AiCallRecordV5)
            and isinstance(record.completion, WorkRefusedCompletionV1)
        )
        if refused:
            self._canaries.discard((native.provider_id, native.account_id, native.model))
        if pending.debit.purpose is CallPurpose.PROBE:
            accepted = (
                False
                if refused
                else self._probe(pending, native, clock_observation=clock_observation)
            )
            if pending.debit.output_schema_id == CANARY_SCHEMA_ID:
                self._record_canary_verdict(pending, entry, accepted=accepted)
        self._state(native, clock_observation=clock_observation)
        del self._pending[native.request_id]
        if self._canary_event is not None:
            self._canary_event.set()
        receipt = CallReceipt(native, parsed, entry.record_hash)
        if not pending.queued.future.done():
            pending.queued.future.set_result(receipt)
        self._wake.set()
        if isinstance(record, AiCallRecordV2) or (
            isinstance(record, AiCallRecordV4) and isinstance(record.dispatch, AiDispatchRecordV2)
        ):
            if self._management_result_event is not None:
                self._management_result_event.set()
        elif isinstance(record, AiCallRecord) and self._order_decision_consumer is not None:
            self._order_decision_consumer(record)
        return receipt

    def _debit_record_hash(self, debit: NativeAiDispatch) -> str:
        matches = [
            entry.record_hash
            for entry in self.journal.replay()
            if isinstance(
                entry.record,
                (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4),
            )
            and entry.record == debit
        ]
        if len(matches) != 1:
            raise RuntimeRefusedError("DURABLE_DISPATCH_REQUIRED")
        return matches[0]

    def submit_management_review_job(self, job: BrainJob) -> asyncio.Future[CallReceipt]:
        """Persist the real recovered review before the existing queue may debit it.

        An uncertain charged call is never repeated. Completed journal results
        remain available across restart; they confer no position/apply authority.
        The P6 intake must compare current identity/version/evidence and deadline
        atomically with its own durable disposition.
        """
        if (
            not self.available
            or type(job) is not BrainJob
            or type(job.request) is not ManagementCallRequest
            or type(job.management) is not PreparedManagementContext
            or self._invocations is None
            or job.pack is not None
            or job.symbol is not None
            or job.round_no != 0
            or job.attempt != 0
            or job.episode_id != job.request.scope.episode_id
        ):
            raise RuntimeRefusedError("NATIVE_MANAGEMENT_JOB_REQUIRED")
        self._output_guard_owner()
        request = native_request(job.request)
        if not isinstance(request, ManagementCallRequest):
            raise RuntimeRefusedError("NATIVE_MANAGEMENT_JOB_REQUIRED")
        prepared = PreparedManagementContext(
            request,
            job.management.pack,
            operation_horizon=job.management.operation_horizon,
        )
        if prepared.request != job.management.request:
            raise RuntimeRefusedError("MANAGEMENT_CONTEXT_REFUSED")
        CoreInvocationProducer._intent(job)  # noqa: SLF001 -- Same Core producer validates intent before its request is persisted.
        if any(
            self._prompt_guard(text) is not False
            for text in (request.system_text, request.user_text)
        ):
            self.security(
                SecurityEventKind.SECRET_IN_PROMPT,
                provider=job.provider_id,
                request_id=request.request_id,
            )
            raise RuntimeRefusedError("PROMPT_REFUSED")
        entries = self.journal.replay()
        previous = [
            entry
            for entry in entries
            if isinstance(entry.record, ManagementReviewRecord)
            and entry.record.request_id == request.request_id
        ]
        if len(previous) > 1 or (
            not previous
            and any(
                isinstance(entry.record, AiCallRecordV4)
                and entry.record.request_id == request.request_id
                for entry in entries
            )
        ):
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        fields: dict[str, object] = {
            "request_id": request.request_id,
            "provider_id": job.provider_id,
            "account_id": request.account_id,
            "model_id": request.model_id,
            "attempt": job.attempt,
            "scope": request.scope,
            "pack_document": prepared.pack.document.decode("ascii"),
            "request_sha256": request_sha256(request),
        }
        record_type: type[ManagementReviewRecord | ManagementReviewRecordV2] = (
            ManagementReviewRecord
        )
        if prepared.operation_horizon is not None:
            record_type = ManagementReviewRecordV2
            fields["operation_horizon"] = prepared.operation_horizon
        if previous:
            expected = record_type.model_validate(
                {"at_utc_ns": previous[0].record.at_utc_ns, **fields}, strict=True
            )
            if previous[0].record != expected:
                raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        else:
            if request.deadline_utc_ns <= self.clock.now_utc_ns():
                raise RuntimeRefusedError("DEADLINE_ELAPSED")
            self.journal.append(
                record_type.model_validate(
                    {"at_utc_ns": self.clock.now_utc_ns(), **fields}, strict=True
                )
            )
        completed = [
            entry
            for entry in entries
            if isinstance(entry.record, (AiCallRecordV2, AiCallRecordV4))
            and entry.record.request_id == request.request_id
        ]
        if completed:
            return self._completed_management_review(completed, request, prepared, entries)
        if any(
            isinstance(entry.record, AiDispatchRecordV2)
            and entry.record.request_id == request.request_id
            for entry in entries
        ):
            raise RuntimeRefusedError("MANAGEMENT_DELIVERY_UNCERTAIN")
        return self.submit(replace(job, request=request, management=prepared))

    def _completed_management_review(
        self,
        completed: list[JournalEntry],
        request: ManagementCallRequest,
        prepared: PreparedManagementContext,
        entries: tuple[JournalEntry, ...],
    ) -> asyncio.Future[CallReceipt]:
        if BrainRuntime._management_security_completed(completed, request, entries):
            # The outbox retains the refusal/hash; no original text is invented.
            raise RuntimeRefusedError("MANAGEMENT_OUTPUT_REFUSED")
        if len(completed) != 1:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        call = completed[0].record
        if not isinstance(call, AiCallRecordV2) or call.scope != request.scope:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        deliveries = [
            delivery
            for delivery in ManagementReviewResults(self.journal).pending()
            if delivery.result_record_hash == completed[0].record_hash
        ]
        if len(deliveries) != 1:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        delivery = deliveries[0]
        parsed = (
            prepared.validate_result(call.result.output_json)
            if delivery.answer is not None and call.result.output_json is not None
            else Abstain(
                delivery.refusal_reason or BrainReason.INVALID_OUTPUT,
                "durable review returned no usable answer",
            )
        )
        future: asyncio.Future[CallReceipt] = asyncio.get_running_loop().create_future()
        future.set_result(CallReceipt(call.result, parsed, completed[0].record_hash))
        return future

    def bind_management_result_event(self, event: asyncio.Event) -> None:
        """Wake the existing Core review owner; the event is never a durable ACK."""
        if type(event) is not asyncio.Event or self._management_result_event is not None:
            raise RuntimeRefusedError("MANAGEMENT_RESULT_OWNER_REQUIRED")
        self._management_result_event = event
        if any(
            isinstance(entry.record, AiCallRecordV2)
            or (
                isinstance(entry.record, AiCallRecordV4)
                and isinstance(entry.record.dispatch, AiDispatchRecordV2)
            )
            for entry in self.journal.replay()
        ):
            event.set()

    def _output_guard_owner(self) -> Callable[[str], bool]:
        """Unbound composition is HOLD, never an implicit clean output verdict."""
        if self._output_guard is None:
            raise RuntimeRefusedError("OUTPUT_GUARD_UNAVAILABLE")
        return self._output_guard

    def _output_has_secret(self, text: str) -> bool:
        refused = self._output_guard_owner()(text)
        if type(refused) is not bool:
            raise RuntimeRefusedError("OUTPUT_GUARD_UNAVAILABLE")
        return refused

    def _check_prompt(self, job: BrainJob) -> None:
        request = job.request
        if any(
            self._prompt_guard(text) is not False
            for text in (request.system_text, request.user_text)
        ):
            self.security(
                SecurityEventKind.SECRET_IN_PROMPT,
                provider=job.provider_id,
                request_id=request.request_id,
            )
            raise RuntimeRefusedError("PROMPT_REFUSED")

    async def _read_charter(self, queued: _Queued) -> CharterDigest | None:
        request, reader = queued.job.request, self._charter_reader
        if request.purpose is not CallPurpose.DECISION or reader is None:
            return None
        self._management_remaining(queued.job)
        self._check_prompt(queued.job)
        deadline = queued.charter_deadline_mono_ns
        if deadline is None:
            raise RuntimeRefusedError("CHARTER_DEADLINE_REQUIRED")
        remaining = deadline - self.clock.monotonic_ns()
        if queued.original_call_window is not None:
            remaining = self._ordinary_remaining(queued.job.plan, queued.original_call_window)
        elif not isinstance(request, WorkCallRequestV2):
            remaining = min(remaining, request.deadline_utc_ns - self.clock.now_utc_ns())
        if remaining <= 0:
            raise RuntimeRefusedError("DEADLINE_ELAPSED")
        try:
            async with asyncio.timeout(remaining / NS_PER_S):
                digest = await reader.charter_digest(deadline_ns=deadline)
        except (TimeoutError, OSError):
            raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE") from None
        # Revalidate public DATA, retaining both fields of this one actual read.
        return CharterDigest(digest.revision, digest.sha256)

    @staticmethod
    async def _join_cleanup(
        task: asyncio.Task[_TaskValue], *, allow_cancelled: bool = False
    ) -> None:
        """Finish an owned task even when its waiter is cancelled; retain both failures."""
        cancellation: asyncio.CancelledError | None = None
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError as error:
                waiter = asyncio.current_task()
                if waiter is not None and waiter.cancelling():
                    cancellation = error
            except BaseException:  # The terminal task exception is rethrown below.
                if not task.done():
                    raise
        if task.cancelled():
            if cancellation is not None:
                raise cancellation
            if not allow_cancelled:
                task.result()
            return
        try:
            task.result()
        except BaseException as error:  # Preserve cleanup failure and caller cancellation.
            if cancellation is not None:
                raise BaseExceptionGroup(
                    "CLEANUP_AND_CANCELLATION", [error, cancellation]
                ) from None
            raise
        if cancellation is not None:
            raise cancellation

    @staticmethod
    def _cancel_read(admitting: _Admitting) -> None:
        task = admitting.read_task
        if not task.done() and not task.cancelling():
            task.cancel()

    def _fail_calls(self) -> None:
        self._broken = True
        for row in self._queue:
            self._refuse(row[3], "BRAIN_OWNER_FAILED")
        for pending in self._pending.values():
            self._refuse(pending.queued, "BRAIN_OWNER_FAILED")

    async def _owned_charter_read(self, queued: _Queued) -> CharterDigest | None:
        try:
            return await self._read_charter(queued)
        except asyncio.CancelledError:
            self._refuse(queued, "CORE_STOPPED" if self._closed else "CHARTER_OWNER_UNAVAILABLE")
            raise
        except (RuntimeRefusedError, ValueError):
            raise
        except (
            BaseException
        ) as error:  # Settle the original future before this owned task completes.
            admitting = self._admitting
            if not queued.future.done():
                if admitting is not None:
                    admitting.delivered_error = error
                queued.future.set_exception(error)
            elif admitting is None or not admitting.retiring:
                self._admission_failure = error
            self._fail_calls()
            raise

    async def _admit_charter(self, queued: _Queued) -> CharterDigest | None:
        if queued.job.request.purpose is not CallPurpose.DECISION or self._charter_reader is None:
            return None
        admitting = _Admitting(queued, asyncio.create_task(self._owned_charter_read(queued)))
        self._admitting = admitting

        def retired(_future: asyncio.Future[CallReceipt]) -> None:
            self._cancel_read(admitting)

        queued.future.add_done_callback(retired)
        try:
            return await asyncio.shield(admitting.read_task)
        except asyncio.CancelledError:
            waiter = asyncio.current_task()
            if waiter is not None and waiter.cancelling():
                admitting.retiring = True
                self._cancel_read(admitting)
                await self._join_cleanup(admitting.read_task, allow_cancelled=True)
                raise
            raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE") from None
        except (RuntimeRefusedError, ValueError):
            raise
        except BaseException:  # noqa: BLE001 -- The owned reader retained this failure on the original future or for close.
            return None
        finally:
            queued.future.remove_done_callback(retired)
            self._admitting = None

    def _charter_value(self, digest: CharterDigest | None) -> str:
        if self._charter_reader is not None:
            if digest is None:
                raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE")
            return digest.sha256
        if self._charter is None:
            raise RuntimeRefusedError("CHARTER_OWNER_UNAVAILABLE")
        return self._charter()

    def _check_queued(self, queued: _Queued) -> None:
        if queued.future.done():
            raise RuntimeRefusedError("REQUEST_CANCELLED")
        if self._closed:
            raise RuntimeRefusedError("CORE_STOPPED")
        self._management_remaining(queued.job)
        if queued.original_call_window is not None:
            self._ordinary_remaining(queued.job.plan, queued.original_call_window)
        if (
            queued.original_call_window is None
            and not isinstance(queued.job.request, WorkCallRequestV2)
            and self.clock.now_utc_ns() > queued.job.request.deadline_utc_ns
        ):
            raise RuntimeRefusedError("DEADLINE_ELAPSED")
        if (
            queued.charter_deadline_mono_ns is not None
            and self.clock.monotonic_ns() >= queued.charter_deadline_mono_ns
        ):
            raise RuntimeRefusedError("DEADLINE_ELAPSED")

    def _management_remaining(self, job: BrainJob) -> int | None:
        if isinstance(job.request, WorkCallRequestV2):
            declaration = self._work_declaration(job.request)
            return declaration.operation_window.expires_mono_ns - self.clock.monotonic_ns()
        horizon = (
            job.management.operation_horizon
            if isinstance(job.request, ManagementCallRequest) and job.management is not None
            else None
        )
        if horizon is None:
            return None
        if self._invocations is None:
            raise RuntimeRefusedError("MANAGEMENT_HORIZON_REFUSED")
        return self._invocations.check_management_horizon(horizon)

    @staticmethod
    def _native_management_pending(pending: _Pending) -> bool:
        return (
            pending.queued.job.management is not None
            and pending.queued.job.management.operation_horizon is not None
            and isinstance(pending.debit, AiDispatchRecordV2)
        )

    def _management_completion_prefix(
        self, request_id: str
    ) -> tuple[JournalEntry, JournalEntry, JournalEntry] | None:
        entries = self.journal.replay()
        originals = [
            e
            for e in entries
            if isinstance(e.record, ManagementReviewRecord) and e.record.request_id == request_id
        ]
        debits = [
            e
            for e in entries
            if isinstance(e.record, AiDispatchRecordV2) and e.record.request_id == request_id
        ]
        invocations = [
            e
            for e in entries
            if isinstance(e.record, (AiInvocationRecord, AiInvocationRecordV3))
            and e.record.request_id == request_id
        ]
        completed = [
            e
            for e in entries
            if isinstance(e.record, (AiCallRecordV2, AiCallRecordV4))
            and e.record.request_id == request_id
        ]
        if completed:
            return None
        if not originals or not debits or not invocations:
            return None
        if len(originals) != 1 or len(debits) != 1 or len(invocations) != 1:
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        original, dispatched, invoked = originals[0], debits[0], invocations[0]
        if not (
            isinstance(original.record, ManagementReviewRecordV2)
            and original.record.operation_horizon is not None
            and isinstance(invoked.record, AiInvocationRecordV3)
            and invoked.record.call_payload_sha256 is not None
            and entries.index(original) < entries.index(dispatched) < entries.index(invoked)
        ):
            return None
        return original, dispatched, invoked

    @staticmethod
    def _receipt_from_capture(
        prefix: tuple[JournalEntry, JournalEntry, JournalEntry],
        publication: InvocationPublication,
        captured: tuple[ClockBracketRead, str, str] | None,
        native: BrainCallResult,
    ) -> ManagementCompletionReceiptV1 | None:
        if captured is None:
            return None
        management_call_export(*prefix, publication)
        bracket, boot_id, namespace = captured
        return ManagementCompletionReceiptV1(
            publication=publication,
            received=bracket,
            boot_id=boot_id,
            time_namespace=namespace,
            native_result_sha256=canonical_sha256(native.model_dump(mode="python")),
        )

    def _work_completion_prefix(
        self, request_id: str
    ) -> tuple[JournalEntry, JournalEntry, JournalEntry] | None:
        entries = self.journal.replay()
        if any(
            isinstance(e.record, AiCallRecordV5) and e.record.request_id == request_id
            for e in entries
        ):
            return None
        debits = [
            e
            for e in entries
            if isinstance(e.record, AiDispatchRecordV4) and e.record.request_id == request_id
        ]
        invoked = [
            e
            for e in entries
            if isinstance(e.record, AiInvocationRecordV4) and e.record.request_id == request_id
        ]
        if not debits or not invoked:
            return None
        if len(debits) != 1 or len(invoked) != 1:
            raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
        debit, invocation = debits[0].record, invoked[0].record
        if not isinstance(debit, AiDispatchRecordV4) or not isinstance(
            invocation, AiInvocationRecordV4
        ):
            raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
        originals = [e for e in entries if e.record_hash == debit.declaration_record_hash]
        plans = [e for e in entries if e.record_hash == debit.planned_record_hash]
        if (
            len(originals) != 1
            or not isinstance(originals[0].record, WorkDeclaredRecordV1)
            or len(plans) != 1
            or not isinstance(plans[0].record, AiCallPlannedRecordV2)
        ):
            raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
        plan = plans[0].record
        if (
            not entries.index(originals[0])
            < entries.index(plans[0])
            < entries.index(debits[0])
            < entries.index(invoked[0])
            or plan.request.binding != debit.binding
            or plan.request.declaration_record_hash != originals[0].record_hash
            or plan.request_sha256 != invocation.context.request_sha256
            or invocation.context.dispatch_record_hash != debits[0].record_hash
        ):
            raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
        return originals[0], debits[0], invoked[0]

    async def _recover_work_completion(
        self, session: Session, result: WorkCallResultV2
    ) -> CallReceipt | None:
        """Read one persisted locator off-loop; recovery is terminal DATA, never Parsed."""
        if self._sessions.get(session.provider_id) is not session:
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._output_guard_owner()
        retained = self._pending.get(result.request_id)
        if retained is not None and retained.session is session:
            return self.receive(session, result)
        producer = self._invocations
        prefix = self._work_completion_prefix(result.request_id)
        if producer is None or prefix is None:
            return None
        captured = producer.capture_completion_clock()
        native = WorkCallResultV2.model_validate_json(result.model_dump_json())
        original, dispatched, invoked = prefix
        debit, invocation = dispatched.record, invoked.record
        if not isinstance(debit, AiDispatchRecordV4) or not isinstance(
            invocation, AiInvocationRecordV4
        ):
            raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
        if captured is None or (
            native.context != invocation.context
            or (native.context.provider_id, native.context.runner_uid, native.context.start_nonce)
            != (session.provider_id, session.peer_uid, session.hello.start_nonce)
            or (native.provider_id, native.account_id, native.model)
            != (session.provider_id, debit.account_id, debit.model_id)
            or native.cli_version != session.hello.cli_version
            or (native.model_reported is not None and native.model_reported != debit.model_id)
            or native.started_utc_ns < debit.at_utc_ns
        ):
            return None

        async def audit_and_record() -> CallReceipt | None:
            publication = await producer.read_original_call_export(original, dispatched, invoked)
            if publication is None:
                return None
            work_call_export(original, dispatched, invoked, publication)
            bracket, boot, namespace = captured
            receipt = ManagementCompletionReceiptV1(
                publication=publication,
                received=bracket,
                boot_id=boot,
                time_namespace=namespace,
                native_result_sha256=canonical_sha256(native.model_dump(mode="python")),
            )
            fresh = self._work_completion_prefix(native.request_id)
            if fresh is None:
                return None
            if fresh != prefix:
                raise RuntimeRefusedError("WORK_HISTORY_CONFLICT")
            record, parsed = self._work_completion_record(
                debit, invoked.record_hash, receipt, native, None
            )
            entry = self.journal.append(record)
            completion = CallReceipt(native, parsed, entry.record_hash)
            self._retire_audited_work(retained, completion)
            # No readiness, state promotion, effect or callback from a recovered result.
            if isinstance(record.completion, WorkRefusedCompletionV1):
                self._canaries.discard((native.provider_id, native.account_id, native.model))
            self._wake.set()
            return completion

        task = asyncio.create_task(audit_and_record())
        await self._join_cleanup(task)
        return task.result()

    def _retire_audited_work(self, retained: _Pending | None, receipt: CallReceipt) -> None:
        key = receipt.result.request_id
        if retained is None or self._pending.get(key) is not retained:
            return
        del self._pending[key]
        if not retained.queued.future.done():
            retained.queued.future.set_result(receipt)

    async def receive_completion(  # noqa: C901 -- The owned audit closure keeps append/cancellation in one lifetime.
        self, session: Session, result: BrainCallResult
    ) -> CallReceipt | None:
        """Keep normal receive synchronous; audit a missing MANAGEMENT Pending off-loop.

        The already-authenticated entry and receipt are retained before awaiting
        one original export read. The locally owned task finishes its loop-side
        terminal append even if its caller is cancelled or Runtime clears its
        sessions during shutdown. No recovered result can become Parsed/READY.
        """
        if isinstance(result, WorkCallResultV2):
            return await self._recover_work_completion(session, result)
        if (
            self._sessions.get(session.provider_id) is not session
            or type(result) is not BrainCallResult
        ):
            raise RuntimeRefusedError("CURRENT_SESSION_REQUIRED")
        self._output_guard_owner()
        if result.request_id in self._pending:
            return self.receive(session, result)
        prefix = self._management_completion_prefix(result.request_id)
        if prefix is None or self._invocations is None:
            return self.receive(session, result)
        captured = self._invocations.capture_completion_clock()
        received = self.observe_timing()
        native = BrainCallResult.model_validate(
            result.model_dump(mode="python", warnings="error"), strict=True
        )
        if captured is None:
            return self.receive(session, native)
        original, dispatched, invoked = prefix
        debit, invocation = dispatched.record, invoked.record
        if not isinstance(debit, AiDispatchRecordV2) or not isinstance(
            invocation, AiInvocationRecordV3
        ):
            raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
        if (
            invocation.context.provider_id is not session.provider_id
            or invocation.context.runner_uid != session.peer_uid
            or invocation.context.start_nonce != session.hello.start_nonce
            or (native.provider_id, native.account_id, native.model)
            != (session.provider_id, debit.account_id, debit.model_id)
            or native.cli_version != session.hello.cli_version
            or (native.model_reported is not None and native.model_reported != debit.model_id)
            or native.started_utc_ns < debit.at_utc_ns
        ):
            self.security(
                SecurityEventKind.FRAME_REFUSED,
                uid=session.peer_uid,
                provider=session.provider_id,
                request_id=native.request_id,
            )
            return None
        producer = self._invocations

        async def audit_and_record() -> CallReceipt | None:
            try:
                publication = await producer.read_original_call_export(
                    original, dispatched, invoked
                )
            except (OSError, RuntimeError, ValueError):
                # A concurrent server cancellation must not hide the failed
                # original read in gather(return_exceptions=True).
                self.security(
                    SecurityEventKind.FRAME_REFUSED,
                    uid=session.peer_uid,
                    provider=session.provider_id,
                    request_id=native.request_id,
                )
                raise
            if publication is None:
                return None
            receipt = self._receipt_from_capture(prefix, publication, captured, native)
            if receipt is None:
                return None
            # The journal is authoritative again after I/O. Never re-enter receive,
            # consult cleared sessions or reconstruct a request/check/prompt.
            fresh = self._management_completion_prefix(native.request_id)
            if fresh is None:
                return None
            if fresh != prefix:
                raise RuntimeRefusedError("MANAGEMENT_HISTORY_CONFLICT")
            parsed = Abstain(
                management_completion_time_reason(receipt) or BrainReason.STALE_RESPONSE,
                "original retained semantic context is unavailable",
            )
            record: AiCallRecordV2 | AiCallRecordV4
            if (
                native.output_json is not None
                and native.output_sha256 is not None
                and self._output_has_secret(native.output_json)
            ):
                record = AiCallRecordV4(
                    at_utc_ns=self.clock.now_utc_ns(),
                    request_id=debit.request_id,
                    dispatch_record_hash=dispatched.record_hash,
                    dispatch=debit,
                    core_received_utc_ns=receipt.received.host_utc_ns,
                    received=received,
                    result_started_utc_ns=native.started_utc_ns,
                    result_received_utc_ns=native.received_utc_ns,
                    output_sha256=native.output_sha256,
                    native_result_sha256=receipt.native_result_sha256,
                    completion_receipt=receipt,
                )
                parsed = Abstain(BrainReason.INVALID_OUTPUT, "SECRET_IN_OUTPUT")
            else:
                answered = native.outcome is CallOutcome.OK
                record = AiCallRecordV2(
                    at_utc_ns=self.clock.now_utc_ns(),
                    request_id=debit.request_id,
                    cycle_id=debit.cycle_id,
                    episode_id=debit.episode_id,
                    symbol=None,
                    role=debit.role,
                    purpose=debit.purpose,
                    round_no=debit.round_no,
                    attempt=debit.attempt,
                    output_schema_id=debit.output_schema_id,
                    pack_sha256=debit.pack_sha256,
                    pack_ref=debit.pack_ref,
                    prompt_sha256=debit.prompt_sha256,
                    deadline_utc_ns=debit.deadline_utc_ns,
                    scope_kind="MANAGEMENT",
                    scope=debit.scope,
                    result=native,
                    check=CheckStatus.ABSTAIN if answered else CheckStatus.NOT_CHECKED,
                    check_reason=parsed.reason if answered else None,
                    check_message=parsed.message if answered else None,
                    completion_receipt=receipt,
                )
            entry = self.journal.append(record)
            if isinstance(record, AiCallRecordV4):
                self._canaries.discard((native.provider_id, native.account_id, native.model))
            if self._management_result_event is not None:
                self._management_result_event.set()
            self._wake.set()
            return CallReceipt(native, parsed, entry.record_hash)

        task = asyncio.create_task(audit_and_record())
        await self._join_cleanup(task)
        return task.result()

    def _checked_result(
        self,
        pending: _Pending,
        result: BrainCallResult,
        completion_receipt: ManagementCompletionReceiptV1 | None = None,
    ) -> Parsed | Abstain | None:
        """The original retained cap remains authoritative over the semantic-only B2 clone."""
        if self._native_management_pending(pending):
            if completion_receipt is None or pending.check is None:
                return Abstain(
                    BrainReason.STALE_RESPONSE, "original management receipt is unavailable"
                )
            return pending.check.check_management_completion(result, completion_receipt)
        try:
            self._management_remaining(pending.queued.job)
        except RuntimeRefusedError:
            return Abstain(BrainReason.STALE_RESPONSE, "original management horizon is unavailable")
        return None if pending.check is None else pending.check.check(result)

    def _probe_current(self, pending: _Pending) -> bool:
        """A completed probe grants readiness only in its original still-current context."""
        debit, session, status = pending.debit, pending.session, pending.completed_status
        key = (debit.provider_id, debit.account_id)
        available = self.available
        if (
            not available
            or status is None
            or self._status_completed.get(key) is not status
            or self._sessions.get(debit.provider_id) is not session
        ):
            return False
        try:
            self._installation_check(debit.provider_id)
            self._completed_status(session, debit.account_id)
            self._eligible_state(debit.provider_id, debit.account_id)
            activation, generation = self._probe_context(debit.provider_id, debit.account_id)
        except BudgetRefusedError as error:
            if error.reason is not BrainReason.CLI_ERROR:
                raise
            return False
        except RuntimeRefusedError as error:
            if error.code not in {
                "INSTALLATION_UNAVAILABLE",
                "STATUS_OPERATION_IN_PROGRESS",
                "SIGNED_IN_CONTEXT_REQUIRED",
                "ACTIVE_ACCOUNT_REQUIRED",
                "PROVIDER_DISABLED",
            }:
                raise
            return False
        group = (
            "forecaster"
            if debit.role in {Role.FORECASTER, Role.SCREENER}
            else "final"
            if debit.role is Role.FINAL
            else "advisor"
        )
        spec = self._specs.get(debit.provider_id)
        context = canonical_sha256(
            (
                debit.provider_id,
                debit.account_id,
                activation,
                generation,
                session.hello.start_nonce,
                session.hello.tree_sha256,
                debit.model_id,
            )
        )
        return (
            self.available
            and self._sessions.get(debit.provider_id) is session
            and self._status_completed.get(key) is status
            and self._models.get((debit.provider_id, group)) == debit.model_id
            and spec is not None
            and model_accepted(spec, debit.model_id)
            and (debit.context_ref, debit.context_generation, debit.context_sha256)
            == ("core:" + activation[:59], generation, context)
            and self.clock.now_utc_ns() <= debit.deadline_utc_ns
        )

    def _record_canary_verdict(
        self, pending: _Pending, call: JournalEntry, *, accepted: bool
    ) -> None:
        """Fsync the actual native branch outcome before downstream completion.

        The timestamp is the original actual Clock completion observation.
        Every new reference/serialization/IO failure latches admission and rethrows
        its primary error. Original financial/result/debt records stay intact.
        """
        try:
            entries = self.journal.replay()
            dispatches = [
                row
                for row in entries
                if type(row.record) is AiDispatchRecord and row.record == pending.debit
            ]
            if (
                len(dispatches) != 1
                or not isinstance(call.record, (AiCallRecord, AiCallRecordV4))
                or (
                    isinstance(call.record, AiCallRecordV4)
                    and (
                        accepted
                        or call.record.dispatch != pending.debit
                        or call.record.dispatch_record_hash != dispatches[0].record_hash
                    )
                )
                or call not in entries
                or call.record.request_id != pending.debit.request_id
                or any(
                    type(row.record) is CanaryVerdictRecordV1
                    and row.record.request_id == pending.debit.request_id
                    for row in entries
                )
            ):
                raise JournalBrokenError  # noqa: TRY301 -- The enclosing guard must latch every new post-branch failure.
            self.journal.append(
                CanaryVerdictRecordV1(
                    at_utc_ns=call.record.at_utc_ns,
                    request_id=pending.debit.request_id,
                    dispatch_record_hash=dispatches[0].record_hash,
                    call_record_hash=call.record_hash,
                    verdict=CanaryVerdict.ACCEPTED_CURRENT if accepted else CanaryVerdict.REJECTED,
                )
            )
        except BaseException:
            # Fail closed even when the original accepted branch already ran.
            self._broken = True
            raise

    async def _finish_close(
        self, current_error: BaseException | None, retirement_errors: list[Exception]
    ) -> None:
        try:
            await self._close_runtime(retirement_errors)
        except BaseException as cleanup:
            if current_error is None:
                raise
            raise current_error from cleanup
        if current_error is not None:
            raise current_error

    async def _stop_admission(self) -> list[BaseException]:
        errors: list[BaseException] = []
        admitting = self._admitting
        if admitting is not None:
            admitting.retiring = True
            self._cancel_read(admitting)
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await self._join_cleanup(task, allow_cancelled=True)
            except BaseException as error:  # noqa: BLE001 -- Finish the read retirement before surfacing failure.
                if admitting is None or error is not admitting.delivered_error:
                    errors.append(error)
        if admitting is not None:
            try:
                await self._join_cleanup(admitting.read_task, allow_cancelled=True)
            except BaseException as error:  # noqa: BLE001 -- The reader remains owned even if the pump handled its failure.
                if error is not admitting.delivered_error and all(
                    error is not seen for seen in errors
                ):
                    errors.append(error)
        if self._admission_failure is not None:
            errors.append(self._admission_failure)
            self._admission_failure = None
        return errors

    async def _clear_runtime(self) -> None:
        for view in self._signins.values():
            self._retire_signin(view)
        await self._close_statuses()
        for current in self._current_status_exchanges.values():
            current.phase = _StatusPhase.UNKNOWN
        self._outbox.clear()
        self._status_completed.clear()
        self._signins.clear()
        self._sessions.clear()
        self._reports.clear()
        self._canaries.clear()
        self.check_context_retirement()
        if self._status_exchanges or self._current_status_exchanges:
            raise RuntimeRefusedError("STATUS_CLEANUP_UNCONFIRMED")

    def _retire_account_operations(self) -> list[Exception]:
        retirement_errors: list[Exception] = []
        if self._account_operation_retirement is not None:
            for provider in tuple(self._sessions):
                try:
                    self._account_operation_retirement.retire_provider(provider)
                except Exception as error:  # noqa: BLE001 -- Rethrown after original shutdown cleanup.
                    retirement_errors.append(error)
        return retirement_errors

    async def _close_runtime(self, retirement_errors: list[Exception]) -> None:
        for row in self._queue:
            if row[2] not in self._pending:
                self._refuse(row[3], "CORE_STOPPED")
        errors = await self._stop_admission()
        cancellations = [self.cancel(key) for key in self._pending]
        if cancellations:
            results = await asyncio.gather(*cancellations, return_exceptions=True)
            errors.extend(result for result in results if isinstance(result, BaseException))
        for pending in self._pending.values():
            self._refuse(pending.queued, "CORE_STOPPED")
        self._queue.clear()
        self._queued.clear()
        unretired = [
            key for key, pending in self._pending.items() if self._ordinary_native_pending(pending)
        ]
        for key in tuple(self._pending):
            if key not in unretired:
                del self._pending[key]
        if unretired:
            errors.append(RuntimeRefusedError("NATIVE_RETIREMENT_UNCONFIRMED"))
        try:
            await self._clear_runtime()
        except BaseException as error:  # noqa: BLE001 -- Keep the original cleanup and read-retirement failures together.
            errors.append(error)
        if retirement_errors:
            errors.append(
                ExceptionGroup("ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED", retirement_errors)
            )
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise BaseExceptionGroup("BRAIN_CLEANUP_FAILED", errors)

    def bind_paper_origin_reader(self, read: Callable[[], FinalDecisionOrigin | None]) -> None:
        """Borrow the existing settings owner through the same runtime lifetime."""
        if self._paper_origin_reader is not None or self._task is not None or self._closed:
            raise RuntimeRefusedError("PAPER_SETTINGS_OWNER_BINDING_REFUSED")
        self._paper_origin_reader = read

    def _require_paper_origin(self, original: FinalDecisionOrigin | None) -> None:
        if original is None:
            return
        read = self._paper_origin_reader
        if read is None:
            raise RuntimeRefusedError("PAPER_SETTINGS_OWNER_UNAVAILABLE")
        try:
            current = read()
        except (OSError, RuntimeError, ValueError):
            raise RuntimeRefusedError("PAPER_SETTINGS_OWNER_UNAVAILABLE") from None
        if current != original:
            raise RuntimeRefusedError("PAPER_SETTINGS_SELECTION_CHANGED")

    def _plan_scope(self, plan: AiCallPlannedRecord) -> FinalDecisionOrigin | None:
        entries = self.journal.replay()
        starts = [
            entry.record
            for entry in entries
            if entry.record_hash == plan.started_record_hash
            and isinstance(entry.record, CycleStartedRecordV3)
        ]
        if len(starts) != 1 or (
            starts[0].cycle_id,
            starts[0].pack_sha256,
            starts[0].pack_ref,
        ) != (plan.request.cycle_id, plan.request.pack_sha256, plan.request.pack_ref):
            raise RuntimeRefusedError("PLANNED_START_BINDING_REFUSED")
        if plan.episode_id is None:
            if (
                plan.provider_id not in starts[0].providers
                or plan.original_deadline != starts[0].forecast_deadline
            ):
                raise RuntimeRefusedError("PLANNED_DEADLINE_BINDING_REFUSED")
            return starts[0].final_origin
        opened = [
            entry.record
            for entry in entries
            if entry.record_hash == plan.episode_opened_record_hash
            and isinstance(entry.record, EpisodeOpenedRecord)
        ]
        if len(opened) != 1 or (
            opened[0].cycle_id,
            opened[0].episode_id,
            opened[0].symbol,
            opened[0].started_record_hash,
            opened[0].pack_sha256,
        ) != (
            plan.request.cycle_id,
            plan.episode_id,
            plan.symbol,
            plan.started_record_hash,
            plan.request.pack_sha256,
        ):
            raise RuntimeRefusedError("PLANNED_EPISODE_BINDING_REFUSED")
        if (
            plan.original_deadline.deadline_utc_ns > opened[0].deadline.deadline_utc_ns
            or plan.original_deadline.deadline_exch_ms > opened[0].deadline.deadline_exch_ms
        ):
            raise RuntimeRefusedError("PLANNED_DEADLINE_BINDING_REFUSED")
        original_chain = opened[0].original_routing.to_routing().chains.get(plan.request.role, ())
        if plan.provider_id not in original_chain:
            raise RuntimeRefusedError("PLANNED_ROLE_BINDING_REFUSED")
        if opened[0].final_origin != starts[0].final_origin:
            raise RuntimeRefusedError("PLANNED_EPISODE_BINDING_REFUSED")
        return opened[0].final_origin

    def original_opening_remaining(
        self, opening_record_hash: str, original: OriginalDeadlineV1
    ) -> int:
        """Read the existing physical scope/current owner; grant no admission or retirement."""
        entries = self.journal.replay()
        openings = [
            (index, entry.record)
            for index, entry in enumerate(entries)
            if entry.record_hash == opening_record_hash
            and isinstance(entry.record, EpisodeOpenedRecord)
        ]
        if len(openings) != 1:
            raise RuntimeRefusedError("ORIGINAL_OPENING_SCOPE_REFUSED")
        opened_index, opened = openings[0]
        starts = [
            (index, entry.record)
            for index, entry in enumerate(entries[:opened_index])
            if entry.record_hash == opened.started_record_hash
            and isinstance(entry.record, CycleStartedRecordV3)
        ]
        candidates = [
            (index, entry.record)
            for index, entry in enumerate(entries[:opened_index])
            if entry.record_hash == opened.candidate_record_hash
            and isinstance(entry.record, CandidateRecord)
        ]
        if len(starts) != 1 or len(candidates) != 1:
            raise RuntimeRefusedError("ORIGINAL_OPENING_SCOPE_REFUSED")
        start_index, started = starts[0]
        candidate_index, candidate = candidates[0]
        if (
            not start_index < candidate_index < opened_index
            or (started.cycle_id, started.pack_sha256, started.pack_ref)
            != (opened.cycle_id, opened.pack_sha256, opened.pack_ref)
            or (candidate.cycle_id, candidate.episode_id, candidate.symbol, candidate.pack_ref)
            != (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
            or candidate.verdict is not GateVerdict.CANDIDATE
            or original.origin != opened.deadline.origin
            or original.deadline_utc_ns > opened.deadline.deadline_utc_ns
            or original.deadline_exch_ms > opened.deadline.deadline_exch_ms
        ):
            raise RuntimeRefusedError("ORIGINAL_OPENING_SCOPE_REFUSED")
        parent, window = started.original_call_window, opened.original_call_window
        if (
            parent is None
            or window is None
            or (window.issued_mono_ns, window.boot_id, window.time_namespace)
            != (parent.issued_mono_ns, parent.boot_id, parent.time_namespace)
            or (window.expires_mono_ns > parent.expires_mono_ns)
        ):
            raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_UNAVAILABLE")
        origin = original.origin.observation
        if origin is None or origin.monotonic_ns != window.issued_mono_ns:
            raise RuntimeRefusedError("ORIGINAL_CALL_WINDOW_BINDING_REFUSED")
        current = self._original_clock(window)
        observed = self.observe_timing()
        timing = assess_owned_call_timing(
            original, observed, after=opened.opened, original_window=window
        )
        point = observed.observation
        now = self.clock.monotonic_ns()
        if (
            timing.deadline_mono_ns is None
            or point is None
            or not current.monotonic_after_ns <= point.monotonic_ns <= now
        ):
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        cap = min(timing.deadline_mono_ns, window.expires_mono_ns)
        if now >= cap or timing.state is CallTimingState.LATE:
            raise RuntimeRefusedError("DEADLINE_ELAPSED")
        if timing.state is not CallTimingState.IN_WINDOW:
            raise RuntimeRefusedError("ORIGINAL_DISPATCH_TIMING_UNAVAILABLE")
        return cap - now

    def _plan_window(self, plan: AiCallPlannedRecord) -> OriginalCallWindowV1:
        return _saved_plan_window(self.journal.replay(), plan)

    @staticmethod
    def _original_cap(plan: AiCallPlannedRecord | None, window: OriginalCallWindowV1) -> int:
        if plan is None:
            raise RuntimeRefusedError("ORIGINAL_CALL_PLAN_REQUIRED")
        return _original_role_cap(plan, window)

    def _original_clock(self, window: OriginalCallWindowV1) -> ClockBracketRead:
        captured = self._invocations.capture_completion_clock() if self._invocations else None
        if captured is None:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        bracket, boot, namespace = captured
        if (boot, namespace) != (
            window.boot_id,
            window.time_namespace,
        ) or bracket.monotonic_before_ns < window.issued_mono_ns:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        return bracket

    def _ordinary_remaining(
        self, plan: AiCallPlannedRecord | None, window: OriginalCallWindowV1
    ) -> int:
        cap = self._original_cap(plan, window)
        current = self._original_clock(window)
        now = self.clock.monotonic_ns()
        if now < current.monotonic_after_ns:
            raise RuntimeRefusedError("ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE")
        remaining = cap - now
        if remaining <= 0:
            raise RuntimeRefusedError("DEADLINE_ELAPSED")
        return remaining

    def _dispatch_timing(self, queued: _Queued) -> ExchangeTimingV1 | None:
        if queued.planned_record_hash is None:
            return None
        dispatched = self.observe_timing()
        if queued.original_call_window is not None:
            plan = queued.job.plan
            if plan is None:
                raise RuntimeRefusedError("ORIGINAL_CALL_PLAN_REQUIRED")
            self._ordinary_remaining(plan, queued.original_call_window)
            timing = assess_owned_call_timing(
                plan.original_deadline, dispatched, original_window=queued.original_call_window
            )
            if timing.state is not CallTimingState.IN_WINDOW:
                raise RuntimeRefusedError("ORIGINAL_DISPATCH_TIMING_UNAVAILABLE")
        return dispatched

    def _plan_job(self, job: BrainJob) -> tuple[str | None, FinalDecisionOrigin | None]:
        if isinstance(job.request, WorkCallRequestV2):
            return self._plan_work_job(job), None
        if job.plan is None:
            return None, None
        if not isinstance(job.request, BrainCallRequest):
            raise RuntimeRefusedError("ORDINARY_PLAN_REQUIRED")
        plan = AiCallPlannedRecord.model_validate(job.plan.model_dump(mode="python"), strict=True)
        if (
            plan.request,
            plan.provider_id,
            plan.episode_id,
            plan.symbol,
            plan.round_no,
            plan.attempt,
        ) != (job.request, job.provider_id, job.episode_id, job.symbol, job.round_no, job.attempt):
            raise RuntimeRefusedError("PLANNED_REQUEST_BINDING_REFUSED")
        # The raw request/material must not reach a journal before this boundary.
        self._check_prompt(job)
        if self._invocations is not None and plan.coordinator_work is None:
            self._ordinary_remaining(plan, self._plan_window(plan))
        elif self.clock.now_utc_ns() > plan.request.deadline_utc_ns:
            raise RuntimeRefusedError("DEADLINE_ELAPSED")
        final_origin = self._plan_scope(plan)
        self._require_paper_origin(final_origin)
        self._coordinator_work_context(plan)
        previous = [
            entry
            for entry in self.journal.replay()
            if isinstance(entry.record, AiCallPlannedRecord)
            and entry.record.request.request_id == plan.request.request_id
        ]
        if previous:
            # A replayed plan has no current queue/clock lifetime. Replaying it
            # never renews a timeout or retries a potentially delivered request.
            raise RuntimeRefusedError("PLANNED_REQUEST_ALREADY_EXISTS")
        return self.journal.append(plan).record_hash, final_origin

    def _plan_work_job(self, job: BrainJob) -> str:
        if not isinstance(job.request, WorkCallRequestV2):
            raise RuntimeRefusedError("WORK_PLAN_REQUIRED")
        if job.work_plan is None or job.plan is not None or self._invocations is None:
            raise RuntimeRefusedError("WORK_PLAN_REQUIRED")
        work_plan = AiCallPlannedRecordV2.model_validate_json(job.work_plan.model_dump_json())
        if work_plan.request != job.request:
            raise RuntimeRefusedError("WORK_PLAN_BINDING_REFUSED")
        declaration = self._work_declaration(job.request)
        descendants = tuple(
            i.work_id
            for i in declaration.graph.items
            if i.definition.parent_work_id == job.request.binding.definition.work.work_id
        )
        if descendants and work_plan.input_work is None:
            raise RuntimeRefusedError("WORK_CHILD_EVIDENCE_REQUIRED")
        if work_plan.input_work is not None and (
            work_plan.input_work
            != self.work_evidence(job.request.declaration_record_hash, members=descendants)
            or not self._work_user_evidence(job.request, work_plan.input_work)
        ):
            raise RuntimeRefusedError("WORK_CHILD_EVIDENCE_BINDING_REFUSED")
        self._check_prompt(job)
        self._invocations.check(job)
        if job.request.binding.definition.attempt == 1:
            self._work_repair_context(job.request)
        if any(
            isinstance(e.record, AiCallPlannedRecordV2)
            and (
                e.record.request.request_id == work_plan.request.request_id
                or (
                    e.record.request.binding.definition.work.work_id,
                    e.record.request.binding.definition.round_no,
                    e.record.request.binding.definition.attempt,
                )
                == (
                    work_plan.request.binding.definition.work.work_id,
                    work_plan.request.binding.definition.round_no,
                    work_plan.request.binding.definition.attempt,
                )
            )
            for e in self.journal.replay()
        ):
            raise RuntimeRefusedError("WORK_REQUEST_ALREADY_EXISTS")
        return self.journal.append(work_plan).record_hash

    def _work_repair_context(self, request: WorkCallRequestV2) -> None:
        """An explicit repair names the actual invalid original; it never exempts accounting."""
        definition = request.binding.definition
        entries = self.journal.replay()
        originals = [
            e
            for e in entries
            if isinstance(e.record, AiCallPlannedRecordV2)
            and e.record.request.binding.definition.work == definition.work
            and e.record.request.binding.definition.round_no == definition.round_no
            and e.record.request.binding.definition.attempt == 0
        ]
        if len(originals) != 1 or not isinstance(originals[0].record, AiCallPlannedRecordV2):
            raise RuntimeRefusedError("WORK_REPAIR_CONTEXT_REFUSED")
        first = originals[0].record.request
        completions = [
            e.record
            for e in entries
            if isinstance(e.record, AiCallRecordV5) and e.record.request_id == first.request_id
        ]
        if len(completions) != 1 or not isinstance(completions[0], AiCallRecordV5):
            raise RuntimeRefusedError("WORK_REPAIR_CONTEXT_REFUSED")
        completion = completions[0].completion
        if (
            not isinstance(completion, WorkCheckedCompletionV1)
            or completion.check is not CheckStatus.ABSTAIN
            or completion.check_reason is not BrainReason.INVALID_OUTPUT
            or not completion.check_message
            or completion.check_message not in request.user_text
            or (first.model_id, first.output_schema_id, first.account_id, first.deadline_utc_ns)
            != (
                request.model_id,
                request.output_schema_id,
                request.account_id,
                request.deadline_utc_ns,
            )
        ):
            raise RuntimeRefusedError("WORK_REPAIR_CONTEXT_REFUSED")

    @staticmethod
    def _timed_answer(
        pending: _Pending,
        parsed: Parsed | Abstain | None,
        received: ExchangeTimingV1,
    ) -> Parsed | Abstain | None:
        if not isinstance(pending.debit, AiDispatchRecordV3) or not isinstance(parsed, Parsed):
            return parsed
        plan = pending.queued.job.plan
        if plan is None:
            raise RuntimeRefusedError("ORIGINAL_CALL_PLAN_REQUIRED")
        if received.exchange_ms is None:
            return Abstain(BrainReason.STALE_RESPONSE, "Original Core exchange receipt unavailable")
        if received.exchange_ms > plan.original_deadline.deadline_exch_ms:
            return Abstain(BrainReason.LATE, "Original Core exchange deadline elapsed")
        return parsed
