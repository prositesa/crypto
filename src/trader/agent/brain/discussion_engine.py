"""B9 fresh discussion orchestration over the original Core runtime.

Only EARLY DecisionRecords are written: no intent or order authority. The
preparer and mark source are required composition seams, never native proof.

A durable v1 dispatch has a UTC deadline but no exchange-time deadline anchor.
Consequently an unfinished episode with dispatches from a previous engine is
REFUSED, never reissued or assigned an invented UTC/exchange conversion. Fresh
calls keep their original exchange deadlines in this engine until completion.
A future versioned journal producer must durably bind request id, exchange
issue/deadline and corresponding UTC observation before resumed hopping can be
accepted. Existing terminal decisions remain idempotently readable.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.call_timing import assess_owned_call_timing
from trader.agent.brain.candidates import candidate_plan as gate_plan
from trader.agent.brain.candidates import debate_history
from trader.agent.brain.daily_snapshots import DailySnapshotRefusedError, eligible_snapshot_entries
from trader.agent.brain.debate import (
    CallOrder,
    Ended,
    Episode,
    Marks,
    RoleCall,
    decision_record,
    open_episode,
    step,
)
from trader.agent.brain.discussion import DEFAULT_DRIFT_SIGMA, CalibrationContext, RoundMaterial
from trader.agent.brain.discussion import candidate_plan as forecast_plan
from trader.agent.brain.pool import PoolRefusedError, original_call_plan
from trader.agent.brain.prompts import CompiledBrainCall
from trader.agent.brain.routing import (
    DISCUSSION_SEAT_ROLES,
    DecisionRoute,
    decision_seat_state,
    live_decision_seat_state,
)
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader.agent.brain.timing import deadline_at_exchange, deadline_within
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import PreparedGroundedContext, prepare_grounded_context
from trader_domain.brain_ensemble import (
    DEFAULT_ROUTING,
    Candidate,
    DebateCounters,
    EnsemblePolicy,
    RoleAnswer,
    RoleRouting,
    SeatState,
    Skip,
)
from trader_domain.brain_ids import MAX_INT64, request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind, OriginalCallWindowV1
from trader_domain.brain_outputs import (
    Abstain,
    AdvisorV1,
    DecisionV1,
    DecisionV2,
    ForecastV1,
    GroundingPolicy,
    Parsed,
    SchemaMode,
    parse_recorded_output,
    structured_view,
)
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CandidateRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleRequestState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV3,
    EnsemblePolicySnapshotV1,
    EpisodeOpenedRecord,
    GateVerdict,
    JournalEntry,
    OriginalDeadlineV1,
    RoutingSnapshotV1,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from trader_domain.brain_records import OriginalSingleScopeV1, RecordedClockObservationV1
    from trader_domain.clock import Clock

_PERIOD_MS: Final = 900_000
_NS_PER_MS: Final = 1_000_000
_DAY_MS: Final = 86_400_000
_MAX_CLEANUP_MS: Final = 10_000


class DiscussionRefusedError(RuntimeError):
    """A fixed code; no prompt, answer, credential or foreign exception text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SeatRoute(Protocol):
    @property
    def provider_id(self) -> ProviderId: ...

    @property
    def account_id(self) -> str: ...

    @property
    def model_id(self) -> str: ...


class DecisionSeats(Protocol):
    def decision_routes(self, role: Role) -> tuple[SeatRoute, ...]: ...


class DiscussionPreparer(Protocol):
    def __call__(  # noqa: PLR0913, PLR0917 - explicit owned preparation contract
        self,
        route: SeatRoute,
        episode: Episode,
        call: RoleCall,
        material: RoundMaterial,
        pack: EvidencePack,
        deadline_utc_ns: int,
        attempt: int,
        repair_message: str | None,
    ) -> PreparedGroundedContext | CompiledBrainCall: ...


@dataclass(frozen=True, slots=True)
class EpisodeLedger:
    """Actual immutable journal rows, with no invented exchange deadlines."""

    dispatches: tuple[AiDispatchRecord | AiDispatchRecordV3, ...]
    answers: tuple[RoleAnswer, ...]


def _answer(row: AiCallRecord | AiCallRecordV3 | AiCallRecordV4) -> RoleAnswer:
    if isinstance(row, AiCallRecordV4):
        debit = row.dispatch
        if debit.pack_ref is None:
            raise DiscussionRefusedError("DISCUSSION_PACK_REQUIRED")
        return RoleAnswer(
            debit.role,
            debit.provider_id,
            debit.account_id,
            row.request_id,
            debit.pack_ref,
            None,
            BrainReason.INVALID_OUTPUT,
        )
    answer: AdvisorV1 | DecisionV1 | DecisionV2 | None = None
    reason = row.check_reason or row.result.reason
    # V3's Core check uses its captured receipt. The later journal stamp does
    # not replace that observation; historical v1 keeps its original policy.
    if not isinstance(row, AiCallRecordV3) and (
        row.at_utc_ns > row.deadline_utc_ns or row.result.received_utc_ns > row.deadline_utc_ns
    ):
        reason = BrainReason.LATE
    elif row.check is CheckStatus.PARSED:
        if row.result.output_json is None:
            raise DiscussionRefusedError("DISCUSSION_PARSED_OUTPUT_REQUIRED")
        raw = canonical_bytes(loads_strict(row.result.output_json.encode("utf-8")))
        if row.role is Role.FINAL:
            if row.output_schema_id not in {"brain.decision.v1", "brain.decision.v2"}:
                raise DiscussionRefusedError("DISCUSSION_FINAL_SCHEMA_REFUSED")
            parsed = parse_recorded_output(
                raw.decode("ascii"), row.output_schema_id, mode=SchemaMode.NATIVE
            )
            if not isinstance(parsed, Parsed) or not isinstance(
                parsed.answer, DecisionV1 | DecisionV2
            ):
                raise DiscussionRefusedError("DISCUSSION_PARSED_FINAL_REQUIRED")
            answer = parsed.answer
        else:
            answer = AdvisorV1.model_validate_json(raw)
    elif reason is None:
        raise DiscussionRefusedError("DISCUSSION_ABSENCE_REASON_REQUIRED")
    if row.pack_ref is None:
        raise DiscussionRefusedError("DISCUSSION_PACK_REQUIRED")
    return RoleAnswer(
        row.role,
        row.result.provider_id,
        row.result.account_id,
        row.request_id,
        row.pack_ref,
        answer,
        None if answer is not None else reason,
    )


def _binding(
    call: AiCallRecord | AiCallRecordV3 | AiCallRecordV4,
    debit: AiDispatchRecord | AiDispatchRecordV3,
    debit_hash: str | None = None,
) -> bool:
    if isinstance(call, AiCallRecordV4):
        return call.dispatch == debit and call.dispatch_record_hash == debit_hash
    timed = isinstance(call, AiCallRecordV3)
    return (
        timed == isinstance(debit, AiDispatchRecordV3)
        and (not isinstance(call, AiCallRecordV3) or call.dispatch_record_hash == debit_hash)
        and (
            call.request_id,
            call.cycle_id,
            call.episode_id,
            call.symbol,
            call.role,
            call.purpose,
            call.round_no,
            call.attempt,
            call.output_schema_id,
            call.pack_sha256,
            call.pack_ref,
            call.prompt_sha256,
            call.deadline_utc_ns,
            call.result.provider_id,
            call.result.account_id,
            call.result.model,
        )
        == (
            debit.request_id,
            debit.cycle_id,
            debit.episode_id,
            debit.symbol,
            debit.role,
            debit.purpose,
            debit.round_no,
            debit.attempt,
            debit.output_schema_id,
            debit.pack_sha256,
            debit.pack_ref,
            debit.prompt_sha256,
            debit.deadline_utc_ns,
            debit.provider_id,
            debit.account_id,
            debit.model_id,
        )
        and debit.at_utc_ns <= call.at_utc_ns
    )


def _repair_binding(
    row: AiDispatchRecord | AiDispatchRecordV3,
    previous: list[AiDispatchRecord | AiDispatchRecordV3],
    answers: dict[str, AiCallRecord | AiCallRecordV3 | AiCallRecordV4],
) -> None:
    if row.attempt:
        if len(previous) != 1 or previous[0].attempt != 0:
            raise DiscussionRefusedError("DISCUSSION_REPAIR_BINDING_REFUSED")
        original = previous[0]
        if (row.account_id, row.model_id, row.deadline_utc_ns) != (
            original.account_id,
            original.model_id,
            original.deadline_utc_ns,
        ):
            raise DiscussionRefusedError("DISCUSSION_REPAIR_CONTEXT_REFUSED")
        failed = answers.get(original.request_id)
        if (
            failed is None
            or isinstance(failed, AiCallRecordV4)
            or failed.check_reason is not BrainReason.INVALID_OUTPUT
        ):
            raise DiscussionRefusedError("DISCUSSION_REPAIR_NOT_INVALID_OUTPUT")
        if row.at_utc_ns < failed.at_utc_ns:
            raise DiscussionRefusedError("DISCUSSION_REPAIR_PRECEDES_RESULT")
    elif previous:
        raise DiscussionRefusedError("DISCUSSION_DUPLICATE_ROLE_CALL")


def episode_ledger(entries: Sequence[JournalEntry], episode_id: str) -> EpisodeLedger:
    """Read exact issued calls and checked answers; duplicates/foreign rows refuse.

    A checked output may be parsed again as data, but it grants no route or
    transport authority. Each answer must follow and bind its actual debit.
    An INVALID_OUTPUT may have one attempt-1 repair; other retries refuse.
    """
    debits: dict[str, AiDispatchRecord | AiDispatchRecordV3] = {}
    answers: dict[str, AiCallRecord | AiCallRecordV3 | AiCallRecordV4] = {}
    scopes: dict[tuple[int, Role, ProviderId], list[AiDispatchRecord | AiDispatchRecordV3]] = {}
    debit_hashes: dict[str, str] = {}
    for entry in entries:
        row = entry.record
        if not isinstance(
            row,
            (AiDispatchRecord, AiDispatchRecordV3, AiCallRecord, AiCallRecordV3, AiCallRecordV4),
        ):
            continue
        facts = row.dispatch if isinstance(row, AiCallRecordV4) else row
        if facts.episode_id != episode_id:
            continue
        if facts.purpose is not CallPurpose.DECISION or facts.role not in DISCUSSION_SEAT_ROLES:
            raise DiscussionRefusedError("DISCUSSION_FOREIGN_RECORD")
        if isinstance(row, (AiDispatchRecord, AiDispatchRecordV3)):
            if row.request_id in debits:
                raise DiscussionRefusedError("DISCUSSION_DUPLICATE_DISPATCH")
            key = (row.round_no, row.role, row.provider_id)
            previous = scopes.setdefault(key, [])
            _repair_binding(row, previous, answers)
            debits[row.request_id] = row
            debit_hashes[row.request_id] = entry.record_hash
            previous.append(row)
        else:
            debit = debits.get(row.request_id)
            if debit is None or not _binding(row, debit, debit_hashes.get(row.request_id)):
                raise DiscussionRefusedError("DISCUSSION_CALL_BINDING_REFUSED")
            if row.request_id in answers:
                raise DiscussionRefusedError("DISCUSSION_DUPLICATE_ANSWER")
            answers[row.request_id] = row
    return EpisodeLedger(tuple(debits.values()), tuple(_answer(row) for row in answers.values()))


def _closed_forecasts(
    entries: tuple[JournalEntry, ...], cycle_id: str
) -> tuple[tuple[ProviderId, ForecastV1], ...]:
    endings = [
        (index, entry.record)
        for index, entry in enumerate(entries)
        if isinstance(entry.record, CycleFinishedRecord) and entry.record.cycle_id == cycle_id
    ]
    if len(endings) != 1:
        raise DiscussionRefusedError("DISCUSSION_CLOSED_CYCLE_REQUIRED")
    end_index, finish = endings[0]
    by_hash = {entry.record_hash: (index, entry.record) for index, entry in enumerate(entries)}
    found = []
    for original in finish.requests:
        if original.state is not CycleRequestState.RESULT_RECORDED:
            continue
        selected = by_hash.get(original.result_record_hash or "")
        if selected is None:
            raise DiscussionRefusedError("DISCUSSION_FORECAST_BINDING_REFUSED")
        index, row = selected
        if isinstance(row, AiCallRecordV4):
            debit = row.dispatch
            original_debit = by_hash.get(row.dispatch_record_hash)
            if (
                index >= end_index
                or row.request_id != original.request_id
                or debit.cycle_id != cycle_id
                or debit.provider_id is not original.provider_id
                or debit.role is not Role.FORECASTER
                or original_debit is None
                or original_debit[0] >= index
                or original_debit[1] != debit
            ):
                raise DiscussionRefusedError("DISCUSSION_FORECAST_BINDING_REFUSED")
            continue  # A durable Core refusal contributes no forecast or stance.
        if not isinstance(row, (AiCallRecord, AiCallRecordV3)) or (
            index >= end_index
            or row.at_utc_ns > finish.at_utc_ns
            or row.request_id != original.request_id
            or row.cycle_id != cycle_id
            or row.result.provider_id is not original.provider_id
            or row.role is not Role.FORECASTER
        ):
            raise DiscussionRefusedError("DISCUSSION_FORECAST_BINDING_REFUSED")
        if row.check is CheckStatus.PARSED and row.result.output_json is not None:
            found.append(
                (
                    row.result.provider_id,
                    ForecastV1.model_validate_json(
                        canonical_bytes(loads_strict(row.result.output_json.encode("utf-8")))
                    ),
                )
            )
    return tuple(found)


@dataclass(frozen=True, slots=True)
class EpisodeRun:
    decision_hash: str | None
    reason: str | None


@dataclass(frozen=True, slots=True)
class _Route:
    provider_id: ProviderId
    account_id: str
    model_id: str


@dataclass(slots=True)
class _Issued:
    call: RoleCall
    route: _Route
    deadlines: dict[int, int]
    contexts: dict[int, PreparedGroundedContext]
    original_deadline: OriginalDeadlineV1 | None = None


def _integer(value: int) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise DiscussionRefusedError("DISCUSSION_CLOCK_REQUIRED")
    return value


class DiscussionEngine:
    """Single in-process owner; production composition serializes this journal.

    New calls are always submitted to the actual BrainRuntime and rechecked
    there. Lost in-memory deadlines refuse recovery instead of replaying calls.
    No method activates a provider or changes routing/configuration.
    """

    def __init__(  # noqa: PLR0913 - explicit composition ports
        self,
        runtime: BrainRuntime,
        clock: Clock,
        *,
        seats: DecisionSeats,
        prepare: DiscussionPreparer | None,
        marks: Callable[[str], Decimal | None],
        exchange_ms: Callable[[], int],
        load_pack: Callable[[str], EvidencePack | None],
        policy: EnsemblePolicy,
        original_routes: Callable[
            [Role, str],
            tuple[tuple[DecisionRoute, ...], RecordedClockObservationV1],
        ]
        | None = None,
        routing: RoleRouting = DEFAULT_ROUTING,
        drift_sigma: Decimal = DEFAULT_DRIFT_SIGMA,
        final_book: RiskBook | None = None,
        cleanup_timeout_ms: int = 2000,
    ) -> None:
        if type(policy) is not EnsemblePolicy:
            raise DiscussionRefusedError("DISCUSSION_OWNER_REQUIRED")
        if original_routes is not None and not callable(original_routes):
            raise DiscussionRefusedError("DISCUSSION_OWNER_REQUIRED")
        if not all(callable(port) for port in (marks, exchange_ms, load_pack)):
            raise DiscussionRefusedError("DISCUSSION_OWNER_REQUIRED")
        if type(cleanup_timeout_ms) is not int or not 1 <= cleanup_timeout_ms <= _MAX_CLEANUP_MS:
            raise DiscussionRefusedError("DISCUSSION_CLEANUP_POLICY_REQUIRED")
        self._cleanup_timeout_s = cleanup_timeout_ms / 1000
        self._drift_sigma = drift_sigma
        if final_book is not None and (
            type(final_book) is not RiskBook
            or final_book not in (RiskBook.PAPER, RiskBook.SIMULATION)
        ):
            raise DiscussionRefusedError("DISCUSSION_NON_LIVE_BOOK_REQUIRED")
        self._final_book = final_book
        self.runtime, self.clock = runtime, clock
        self._seats, self._prepare, self._marks = seats, prepare, marks
        self._original_routes = original_routes
        self._exchange, self._load, self._policy, self._routing = (
            exchange_ms,
            load_pack,
            policy,
            routing,
        )
        self._running = False
        self._issued: dict[str, _Issued] = {}
        self._local_absences: dict[str, RoleAnswer] = {}
        self.cleanup_debt: tuple[str, ...] = ()
        self._cleanup_tasks: set[asyncio.Task[None]] = set()
        self._submission_holds: set[str] = set()
        self._original_timing = False

    def _entries(self) -> tuple[JournalEntry, ...]:
        return self.runtime.journal.replay()

    def _utc(self) -> int:
        return _integer(self.clock.now_utc_ns())

    def _open(  # noqa: C901, PLR0912, PLR0915 -- Original prefix, candidate, policy and deadline are bound together before any call.
        self,
        entries: tuple[JournalEntry, ...],
        episode_id: str,
        *,
        policy_override: EnsemblePolicy | None = None,
        drift_sigma: Decimal | None = None,
        settings_sha256: str | None = None,
    ) -> tuple[Episode, EvidencePack, str | None]:
        candidates = [
            (index, entry)
            for index, entry in enumerate(entries)
            if type(entry.record) is CandidateRecord
            and entry.record.episode_id == episode_id
            and entry.record.verdict is GateVerdict.CANDIDATE
        ]
        if len(candidates) != 1:
            raise DiscussionRefusedError("DISCUSSION_DURABLE_CANDIDATE_REQUIRED")
        _, native = candidates[0]
        candidate = native.record
        if not isinstance(candidate, CandidateRecord):
            raise DiscussionRefusedError("DISCUSSION_CANDIDATE_BINDING_REFUSED")
        opening = self._opened(entries, episode_id)
        saved = opening.record if opening is not None else None
        policy = (
            saved.original_ensemble_policy.to_policy()
            if isinstance(saved, EpisodeOpenedRecord)
            else self._policy
            if policy_override is None
            else policy_override
        )
        plan = gate_plan(entries, candidate.cycle_id, load_pack=self._load, policy=policy)
        bound = [
            item
            for item, entry in zip(plan.gated, plan.journaled, strict=True)
            if entry is not None and entry.record_hash == native.record_hash
        ]
        if len(bound) != 1 or not isinstance(bound[0].verdict, Candidate):
            raise DiscussionRefusedError("DISCUSSION_CANDIDATE_BINDING_REFUSED")
        starts = [
            (index, entry.record)
            for index, entry in enumerate(entries)
            if isinstance(
                entry.record, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)
            )
            and entry.record.cycle_id == candidate.cycle_id
        ]
        if len(starts) != 1:
            raise DiscussionRefusedError("DISCUSSION_START_REQUIRED")
        start_index, start = starts[0]
        pack = self._load(start.pack_sha256)
        if pack is None or pack.content_sha256() != start.pack_sha256:
            raise DiscussionRefusedError("DISCUSSION_PACK_REQUIRED")
        forecasts = _closed_forecasts(entries, candidate.cycle_id)
        gated = bound[0]
        verdict = gated.verdict
        if not isinstance(verdict, Candidate):
            raise DiscussionRefusedError("DISCUSSION_CANDIDATE_BINDING_REFUSED")
        # gate_plan has already validated this exact pre-START prefix through
        # the pool owner, including its last snapshots and every member binding.
        # Project that selection; later snapshots never enter an existing episode.
        cut = (
            start.started.exchange_ms
            if isinstance(start, CycleStartedRecordV3)
            else pack.as_of_exch_ms
        )
        try:
            prefix = eligible_snapshot_entries(
                entries[:start_index], as_of_ms=0 if cut is None else cut
            )
        except DailySnapshotRefusedError as error:
            raise DiscussionRefusedError(error.code) from error
        calibration = next(
            (
                entry
                for entry in reversed(prefix)
                if isinstance(
                    entry.record, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2)
                )
            ),
            None,
        )
        weights = next(
            (
                entry.record
                for entry in reversed(prefix)
                if isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
                and (
                    entry.record.snapshot.role,
                    entry.record.snapshot.target_version,
                    entry.record.snapshot.horizon_s,
                )
                == (Role.FORECASTER, TARGET_VERSION, candidate.horizon_s)
            ),
            None,
        )
        context = (
            CalibrationContext(calibration.record_hash, calibration.record, weights.snapshot)
            if calibration is not None
            and isinstance(
                calibration.record, (CalibrationSnapshotRecord, CalibrationSnapshotRecordV2)
            )
            and weights is not None
            else None
        )
        if isinstance(saved, EpisodeOpenedRecord):
            t0_next_ms = saved.t0_next_ms
        elif isinstance(start, CycleStartedRecordV3):
            cadence = start.original_cycle_policy.cadence_s
            if cadence is None:
                raise DiscussionRefusedError("DISCUSSION_ORIGINAL_CADENCE_UNAVAILABLE")
            t0_next_ms = start.boundary_exch_ms + cadence * 1000
        else:
            t0_next_ms = start.boundary_exch_ms + _PERIOD_MS
        actual_drift = (
            saved.original_drift_sigma
            if isinstance(saved, EpisodeOpenedRecord) and saved.original_drift_sigma is not None
            else self._drift_sigma
            if drift_sigma is None
            else drift_sigma
        )
        episode = Episode(
            candidate.cycle_id,
            verdict,
            gated.result,
            forecast_plan(forecasts, verdict),
            t0_next_ms,
            policy,
            drift_sigma=actual_drift,
            calibration=context,
        )
        if opening is not None:
            self._opening_holds(opening, native, entries[start_index], episode)
        completed = self._completed_decision(entries, episode, candidate.at_utc_ns)
        if completed is not None:
            return episode, pack, completed
        if isinstance(saved, EpisodeOpenedRecord):
            if saved.original_call_window is None:
                raise DiscussionRefusedError("DISCUSSION_ORIGINAL_WINDOW_UNAVAILABLE")
            if saved.original_drift_sigma is None or saved.original_settings_sha256 is None:
                raise DiscussionRefusedError("DISCUSSION_ORIGINAL_POLICY_UNAVAILABLE")
            if settings_sha256 is not None and settings_sha256 != saved.original_settings_sha256:
                raise DiscussionRefusedError("DISCUSSION_POLICY_GENERATION_CHANGED")
        # Before this cycle's first candidate, exactly as the candidate gate's cut.
        first = next(
            i
            for i, entry in enumerate(entries)
            if isinstance(entry.record, CandidateRecord)
            and entry.record.cycle_id == candidate.cycle_id
        )
        history = debate_history(entries[:first], before_ms=start.boundary_exch_ms)
        same = [row for row in history if row.symbol == episode.symbol]
        last = max(same, key=lambda row: row.start_ms) if same else None
        counters = DebateCounters(
            start.boundary_exch_ms,
            sum(row.start_ms // _DAY_MS == start.boundary_exch_ms // _DAY_MS for row in history),
            None if last is None else last.side,
            None if last is None else last.start_ms,
        )
        if isinstance(open_episode(episode, counters), Skip):
            raise DiscussionRefusedError("DISCUSSION_ADMISSION_REFUSED")
        if opening is None and self._original_timing:
            self._record_opening(
                native, entries[start_index], episode, settings_sha256=settings_sha256
            )
        return episode, pack, None

    def _routes(
        self,
        entries: tuple[JournalEntry, ...],
        *,
        original: RoleRouting | None = None,
        single: OriginalSingleScopeV1 | None = None,
        opening_record_hash: str | None = None,
    ) -> tuple[RoleRouting, dict[ProviderId, SeatState], dict[tuple[Role, ProviderId], _Route]]:
        accounts = AccountBook(entries)
        now = self._utc()
        routes: dict[tuple[Role, ProviderId], _Route] = {}
        states: dict[ProviderId, SeatState] = {}
        chains: dict[Role, tuple[ProviderId, ...]] = {}
        for role in DISCUSSION_SEAT_ROLES:
            if opening_record_hash is None:
                candidates = tuple(
                    (
                        route,
                        decision_seat_state(accounts, route.provider_id, route.account_id, now),
                    )
                    for route in self._seats.decision_routes(role)
                )
            else:
                if self._original_routes is None:
                    raise DiscussionRefusedError("ORIGINAL_ROUTE_OWNER_UNAVAILABLE")
                native_candidates, route_observation = self._original_routes(
                    role, opening_record_hash
                )
                if route_observation.prefix_hash != entries[-1].record_hash:
                    raise DiscussionRefusedError("DISCUSSION_ROUTE_PREFIX_CHANGED")
                candidates = tuple(
                    (route, live_decision_seat_state(accounts, route, route_observation))
                    for route in native_candidates
                )
            for route, state in candidates:
                if single is not None and (
                    not isinstance(route, DecisionRoute)
                    or (
                        route.provider_id,
                        route.account_id,
                        route.activation_sha256,
                        route.context_generation,
                        route.model_id,
                    )
                    != (
                        single.provider_id,
                        single.account_id,
                        single.activation_sha256,
                        single.context_generation,
                        single.model_for(role),
                    )
                ):
                    continue
                key = (role, route.provider_id)
                if key in routes:
                    raise DiscussionRefusedError("DISCUSSION_DUPLICATE_ROUTE")
                if state is None:
                    raise DiscussionRefusedError("DISCUSSION_ROUTE_ACCOUNT_REFUSED")
                routes[key] = _Route(route.provider_id, route.account_id, route.model_id)
                states[route.provider_id] = state
            chains[role] = tuple(
                provider
                for provider in (self._routing if original is None else original).chains.get(
                    role, ()
                )
                if (role, provider) in routes
            )
        return RoleRouting(chains), states, routes

    def _board(
        self, entries: tuple[JournalEntry, ...], episode: Episode
    ) -> tuple[tuple[RoleCall, ...], tuple[RoleAnswer, ...]]:
        self._restore_issued(entries, episode)
        ledger = episode_ledger(entries, episode.episode_id)
        for debit in ledger.dispatches:
            if debit.pack_ref != episode.pack_ref or debit.symbol != episode.symbol:
                raise DiscussionRefusedError("DISCUSSION_DISPATCH_PACK_REFUSED")
            key = request_id_of(
                episode.episode_id, debit.role, debit.provider_id, 0, round_no=debit.round_no
            )
            original = self._issued.get(key)
            if original is None:
                raise DiscussionRefusedError("DISCUSSION_EXCHANGE_DEADLINE_UNAVAILABLE")
            if original.deadlines.get(debit.attempt) != debit.deadline_utc_ns:
                raise DiscussionRefusedError("DISCUSSION_DEADLINE_BINDING_REFUSED")
        answers = {answer.request_id: answer for answer in ledger.answers}
        opening = self._opened(entries, episode.episode_id)
        expected_book = (
            opening.record.original_final_book
            if opening is not None and isinstance(opening.record, EpisodeOpenedRecord)
            else self._final_book
        )
        calls, held = [], []
        for key, original in self._issued.items():
            if key != request_id_of(
                episode.episode_id,
                original.call.role,
                original.call.provider,
                0,
                round_no=original.call.round_no,
            ):
                continue
            calls.append(original.call)
            repaired = request_id_of(
                episode.episode_id,
                original.call.role,
                original.call.provider,
                1,
                round_no=original.call.round_no,
            )
            answer = answers.get(repaired) if 1 in original.deadlines else answers.get(key)
            observed_absence = self._local_absences.get(key)
            if observed_absence is not None:
                answer = observed_absence
            if answer is not None:
                checked = answer.answer
                mismatch = isinstance(checked, DecisionV2) and checked.book is not expected_book
                held.append(
                    RoleAnswer(
                        answer.role,
                        answer.provider,
                        answer.account_id,
                        key,
                        answer.pack_ref,
                        None if mismatch else checked,
                        BrainReason.INVALID_OUTPUT if mismatch else answer.reason,
                    )
                )
        return tuple(calls), tuple(held)

    def _context(
        self,
        issued: _Issued,
        order: CallOrder,
        episode: Episode,
        pack: EvidencePack,
        deadline: int,
        attempt: int,
        repair_message: str | None,
    ) -> tuple[PreparedGroundedContext, BrainCallRequest, CompiledBrainCall | None]:
        if self._prepare is None:
            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")
        copied_pack = type(pack).model_validate(pack.model_dump(mode="python"), strict=True)
        prepared = self._prepare(
            issued.route,
            episode,
            order.call,
            order.material,
            copied_pack,
            deadline,
            attempt,
            repair_message,
        )
        compiled = prepared if isinstance(prepared, CompiledBrainCall) else None
        context = compiled.prepared if compiled is not None else prepared
        if type(context) is not PreparedGroundedContext:
            raise DiscussionRefusedError("DISCUSSION_PREPARED_CONTEXT_REQUIRED")
        request = context.outbound_request()
        if type(request) is not BrainCallRequest:
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_REQUEST_REQUIRED")
        request = BrainCallRequest.model_validate(
            {name: getattr(request, name) for name in BrainCallRequest.model_fields}, strict=True
        )
        call, route = order.call, issued.route
        opening = self._opened(self._entries(), episode.episode_id)
        expected_book = (
            opening.record.original_final_book
            if opening is not None and isinstance(opening.record, EpisodeOpenedRecord)
            else self._final_book
        )
        schema = (
            ("brain.decision.v1" if expected_book is None else "brain.decision.v2")
            if call.role is Role.FINAL
            else "brain.advisor.v1"
        )
        if (
            request.request_id,
            request.cycle_id,
            request.role,
            request.purpose,
            request.output_schema_id,
            request.account_id,
            request.model_id,
            request.pack_sha256,
            request.pack_ref,
            request.deadline_utc_ns,
        ) != (
            request_id_of(
                episode.episode_id, call.role, call.provider, attempt, round_no=call.round_no
            ),
            episode.cycle_id,
            call.role,
            CallPurpose.DECISION,
            schema,
            route.account_id,
            route.model_id,
            pack.content_sha256(),
            pack.pack_ref,
            deadline,
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_CONTEXT_REFUSED")
        view = context.inspection()
        if (view.provider_id, view.market_pack_sha256, view.symbol) != (
            route.provider_id.value,
            pack.content_sha256(),
            episode.symbol,
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_CONTEXT_REFUSED")
        if (
            repair_message
            and repair_message not in request.user_text
            and (repair_message not in request.system_text)
        ):
            raise DiscussionRefusedError("DISCUSSION_REPAIR_MESSAGE_REFUSED")
        return context, request, compiled

    def _absent(self, issued: _Issued, episode: Episode, reason: BrainReason) -> None:
        call = issued.call
        self._local_absences[call.request_id] = RoleAnswer(
            call.role,
            call.provider,
            issued.route.account_id,
            call.request_id,
            episode.pack_ref,
            None,
            reason,
        )

    def _debt(self, request_id: str) -> None:
        if request_id not in self.cleanup_debt:
            self.cleanup_debt += (request_id,)

    def _cleanup_done(self, task: asyncio.Task[None]) -> None:
        self._cleanup_tasks.discard(task)
        if not task.cancelled():
            task.exception()

    @staticmethod
    def _cleanup_unconfirmed() -> None:
        raise DiscussionRefusedError("DISCUSSION_CLEANUP_UNCONFIRMED")

    async def _cancel[T](self, request_id: str, future: asyncio.Future[T]) -> None:
        """Bound cleanup independently of the expired business deadline.

        A cancellation-suppressing channel cannot force an unbounded await. Its
        retained task and request remain explicit cleanup debt; it grants no
        completed cancellation or provider answer.
        """
        task = asyncio.create_task(self.runtime.cancel(request_id))
        self._cleanup_tasks.add(task)
        task.add_done_callback(self._cleanup_done)
        try:
            done, _ = await asyncio.wait({task}, timeout=self._cleanup_timeout_s)
            if not done:
                self._debt(request_id)
                task.cancel()
                self._cleanup_unconfirmed()
            task.result()
        except BaseException:
            self._debt(request_id)
            if not task.done():
                task.cancel()
            raise
        finally:
            if not future.done():
                future.cancel()
            elif not future.cancelled():
                future.exception()

    def _call_deadline(
        self, issued: _Issued, order: CallOrder, attempt: int, episode: Episode
    ) -> int | None:
        opening = self._opened(self._entries(), episode.episode_id)
        deadline: int | None
        if opening is not None and isinstance(opening.record, EpisodeOpenedRecord):
            if issued.original_deadline is None:
                issued.original_deadline = deadline_within(
                    opening.record.deadline, order.call.deadline_ms
                )
            if opening.record.original_call_window is not None:
                try:
                    self._original_call_remaining(issued, episode)
                except RuntimeRefusedError as error:
                    if attempt == 0:
                        raise DiscussionRefusedError(error.code) from error
                    return None
                return issued.original_deadline.deadline_utc_ns
            observed = self.runtime.observe_timing()
            if observed.exchange_ms is None:
                raise DiscussionRefusedError("DISCUSSION_EXCHANGE_TIME_UNAVAILABLE")
            now = observed.exchange_ms
            deadline = issued.original_deadline.deadline_utc_ns
        else:
            now = _integer(self._exchange())
            deadline = issued.deadlines.get(0)
        remaining_ms = order.call.deadline_ms - now
        if remaining_ms < 0 or (deadline is not None and self._utc() > deadline):
            if attempt == 0:
                raise DiscussionRefusedError("DISCUSSION_CALL_DEADLINE_ELAPSED")
            return None
        return (
            deadline if deadline is not None else _integer(self._utc() + remaining_ms * _NS_PER_MS)
        )

    def _original_call_remaining(self, issued: _Issued, episode: Episode) -> int | None:
        opening = self._opened(self._entries(), episode.episode_id)
        if (
            opening is None
            or not isinstance(opening.record, EpisodeOpenedRecord)
            or opening.record.original_call_window is None
        ):
            return None
        if issued.original_deadline is None:
            raise RuntimeRefusedError("ORIGINAL_CALL_PLAN_REQUIRED")
        return self.runtime.original_opening_remaining(
            opening.record_hash, issued.original_deadline
        )

    async def _cancel_unfinished_attempt[T](
        self, request_id: str, future: asyncio.Future[T]
    ) -> None:
        if future.done():
            return
        try:
            await self._cancel(request_id, future)
        except Exception as cleanup:
            self._debt(request_id)
            raise DiscussionRefusedError("DISCUSSION_CLEANUP_UNCONFIRMED") from cleanup

    async def _attempt(
        self,
        issued: _Issued,
        order: CallOrder,
        episode: Episode,
        pack: EvidencePack,
        attempt: int,
        repair_message: str | None,
    ) -> str | None:
        deadline = self._call_deadline(issued, order, attempt, episode)
        if deadline is None:
            return None
        context, request, compiled = self._context(
            issued, order, episode, pack, deadline, attempt, repair_message
        )
        issued.deadlines[attempt] = deadline
        issued.contexts[attempt] = context
        # Nothing before this point invoked the runtime. Preparation refusal
        # leaves no issued call and can be retried with corrected owned context.
        self._issued[order.call.request_id] = issued
        try:
            future = self.runtime.submit(
                BrainJob(
                    issued.route.provider_id,
                    request,
                    episode.episode_id,
                    episode.symbol,
                    order.call.round_no,
                    attempt,
                    pack,
                    None,
                    InvocationIntent(InvocationKind(order.call.role.value), probe_only=False),
                    plan=self._call_plan(compiled, issued, episode, attempt),
                )
            )
        except RuntimeRefusedError as error:
            self._submission_holds.add(order.call.request_id)
            raise DiscussionRefusedError(error.code) from error
        except BaseException:
            self._submission_holds.add(order.call.request_id)
            raise
        try:
            remaining = self._original_call_remaining(issued, episode)
            if remaining is None:
                remaining = max(0, deadline - self._utc())
            async with asyncio.timeout(remaining / NS_PER_S):
                receipt = await asyncio.shield(future)
        except RuntimeRefusedError as error:
            await self._cancel_unfinished_attempt(request.request_id, future)
            raise DiscussionRefusedError(error.code) from error
        except TimeoutError:
            try:
                await self._cancel(request.request_id, future)
            except Exception as cleanup:
                self._debt(request.request_id)
                raise DiscussionRefusedError("DISCUSSION_CLEANUP_UNCONFIRMED") from cleanup
            self._absent(issued, episode, BrainReason.TIMEOUT)
            return None
        except asyncio.CancelledError:
            try:
                await self._cancel(request.request_id, future)
            except BaseException:  # noqa: BLE001 - original cancellation must remain observable
                self._debt(request.request_id)
            raise
        row = self._completed_call(receipt.journal_hash, request.request_id)
        if isinstance(row, AiCallRecordV4):
            return None  # A security refusal cannot schedule a repair/re-call.
        if not isinstance(row, AiCallRecordV3) and self._completion_late(issued, episode):
            return None
        parsed = context.validate_result(row.result)
        return (
            parsed.message
            if isinstance(parsed, Abstain)
            and parsed.reason is BrainReason.INVALID_OUTPUT
            and row.check_reason is BrainReason.INVALID_OUTPUT
            and attempt == 0
            else None
        )

    def _completion_late(self, issued: _Issued, episode: Episode) -> bool:
        # This is the owner's actual completion observation, independent of UTC.
        if _integer(self._exchange()) > issued.call.deadline_ms:
            self._absent(issued, episode, BrainReason.LATE)
            return True
        return False

    async def _issue_checked(
        self, order: CallOrder, route: _Route, episode: Episode, pack: EvidencePack
    ) -> str | None:
        try:
            await self._issue(order, route, episode, pack)
        except DiscussionRefusedError as error:
            return error.code
        return None

    async def _issue(
        self, order: CallOrder, route: _Route, episode: Episode, pack: EvidencePack
    ) -> None:
        issued = _Issued(order.call, route, {}, {})
        repair = await self._attempt(issued, order, episode, pack, 0, None)
        if repair is not None:
            await self._attempt(issued, order, episode, pack, 1, repair)
        # No native completion is an absent answer, never a fabricated AI_CALL.
        entries = self._entries()
        ids = {
            entry.record.request_id
            for entry in entries
            if isinstance(entry.record, (AiCallRecord, AiCallRecordV3, AiCallRecordV4))
        }
        final_id = request_id_of(
            episode.episode_id,
            order.call.role,
            order.call.provider,
            1 if 1 in issued.deadlines else 0,
            round_no=order.call.round_no,
        )
        if final_id not in ids and order.call.request_id not in self._local_absences:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_CALL_REQUIRED")

    async def run(
        self,
        episode_id: str,
        *,
        policy: EnsemblePolicy | None = None,
        drift_sigma: Decimal | None = None,
        settings_sha256: str | None = None,
    ) -> EpisodeRun:
        """Reserve this event-loop owner without waiting behind another episode."""
        if self._running:
            return EpisodeRun(None, "DISCUSSION_BUSY")
        self._running = True
        try:
            try:
                return await self._run(
                    episode_id,
                    policy=policy,
                    drift_sigma=drift_sigma,
                    settings_sha256=settings_sha256,
                )
            except DiscussionRefusedError as error:
                return EpisodeRun(None, error.code)
        finally:
            self._running = False

    def _check_holds(self) -> None:
        if self._submission_holds:
            raise DiscussionRefusedError("DISCUSSION_SUBMISSION_UNCONFIRMED")
        if self.cleanup_debt:
            raise DiscussionRefusedError("DISCUSSION_CLEANUP_UNCONFIRMED")

    async def _run(
        self,
        episode_id: str,
        *,
        policy: EnsemblePolicy | None = None,
        drift_sigma: Decimal | None = None,
        settings_sha256: str | None = None,
    ) -> EpisodeRun:
        entries = self._entries()
        episode, pack, completed = self._open(
            entries,
            episode_id,
            policy_override=policy,
            drift_sigma=drift_sigma,
            settings_sha256=settings_sha256,
        )
        if completed is not None:
            return EpisodeRun(completed, None)
        self._check_holds()
        self._board(entries, episode)  # Refuse unknown prior dispatch before any call.
        if self._prepare is None:
            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")
        while True:
            entries = self._entries()
            calls, answers = self._board(entries, episode)
            opening = self._opened(entries, episode.episode_id)
            opened = None if opening is None else opening.record
            routing, states, routes = self._routes(
                entries,
                original=opened.original_routing.to_routing()
                if isinstance(opened, EpisodeOpenedRecord)
                else None,
                single=opened.original_single_scope
                if isinstance(opened, EpisodeOpenedRecord)
                else None,
                opening_record_hash=opening.record_hash
                if opening is not None
                and isinstance(opened, EpisodeOpenedRecord)
                and opened.original_call_window is not None
                else None,
            )
            facts = pack.facts_of(episode.symbol)
            mark = self._marks(episode.symbol)
            if facts is None or facts.stats is None or mark is None:
                raise DiscussionRefusedError("DISCUSSION_MARK_REQUIRED")
            current = step(
                episode,
                routing=routing,
                states=states,
                calls=calls,
                answers=answers,
                now_ms=_integer(self._exchange()),
                marks=Marks(mark, Decimal(facts.mark.mark), Decimal(facts.stats.sigma_1h)),
            )
            if isinstance(current, Ended):
                # The owner is reserved: no await between final reread and append.
                latest = self._entries()
                if any(
                    isinstance(entry.record, (DecisionRecord, DecisionRecordV3))
                    and entry.record.episode_id == episode_id
                    for entry in latest
                ):
                    raise DiscussionRefusedError("DISCUSSION_CONCURRENT_DECISION")
                return EpisodeRun(self._publish_decision(episode, current), None)
            if not current.orders:
                raise DiscussionRefusedError("DISCUSSION_PENDING_RESTART_UNAVAILABLE")
            tasks: list[asyncio.Task[str | None]] = []
            async with asyncio.TaskGroup() as group:
                for order in current.orders:
                    route = routes.get((order.call.role, order.call.provider))
                    if route is None:
                        raise DiscussionRefusedError("DISCUSSION_ROUTE_REQUIRED")
                    tasks.append(
                        group.create_task(self._issue_checked(order, route, episode, pack))
                    )
            for task in tasks:
                reason = task.result()
                if reason is not None:
                    raise DiscussionRefusedError(reason)

    def bind_original_timing(self) -> None:
        if self._running or self._issued or self._cleanup_tasks:
            raise DiscussionRefusedError("ORIGINAL_TIMING_BINDING_REFUSED")
        self._original_timing = True

    @staticmethod
    def _opened(entries: Sequence[JournalEntry], episode_id: str) -> JournalEntry | None:
        opened = [
            entry
            for entry in entries
            if isinstance(entry.record, EpisodeOpenedRecord)
            and entry.record.episode_id == episode_id
        ]
        if len(opened) > 1:
            raise DiscussionRefusedError("DISCUSSION_DUPLICATE_OPENING")
        return opened[0] if opened else None

    @staticmethod
    def _completed_decision(
        entries: tuple[JournalEntry, ...], episode: Episode, candidate_utc_ns: int
    ) -> str | None:
        decisions = [
            entry
            for entry in entries
            if isinstance(entry.record, (DecisionRecord, DecisionRecordV3))
            and entry.record.episode_id == episode.episode_id
        ]
        if len(decisions) > 1:
            raise DiscussionRefusedError("DISCUSSION_DUPLICATE_DECISION")
        if decisions:
            row = decisions[0].record
            if not isinstance(row, (DecisionRecord, DecisionRecordV3)):
                raise DiscussionRefusedError("DISCUSSION_DECISION_BINDING_REFUSED")
            if row.outcome.pack_ref != episode.pack_ref or row.at_utc_ns < candidate_utc_ns:
                raise DiscussionRefusedError("DISCUSSION_DECISION_BINDING_REFUSED")
            return decisions[0].record_hash
        return None

    @staticmethod
    def _opening_window(
        parent: OriginalCallWindowV1 | None, deadline: OriginalDeadlineV1
    ) -> OriginalCallWindowV1:
        if parent is None:
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_WINDOW_UNAVAILABLE")
        origin = deadline.origin.observation
        expires = assess_owned_call_timing(deadline, deadline.origin).deadline_mono_ns
        if (
            origin is None
            or expires is None
            or parent.issued_mono_ns != origin.monotonic_ns
            or expires > parent.expires_mono_ns
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_WINDOW_REFUSED")
        if expires == parent.expires_mono_ns:
            return parent
        return OriginalCallWindowV1(
            issued_mono_ns=parent.issued_mono_ns,
            expires_mono_ns=expires,
            boot_id=parent.boot_id,
            time_namespace=parent.time_namespace,
        )

    @staticmethod
    def _opening_holds(
        opening: JournalEntry, candidate: JournalEntry, start: JournalEntry, episode: Episode
    ) -> None:
        saved, original = opening.record, start.record
        if not isinstance(saved, EpisodeOpenedRecord) or not isinstance(
            original, CycleStartedRecordV3
        ):
            raise DiscussionRefusedError("DISCUSSION_OPENING_BINDING_REFUSED")
        if (
            saved.candidate_record_hash,
            saved.started_record_hash,
            saved.pack_ref,
            saved.t0_next_ms,
            saved.original_final_book,
            saved.final_origin,
            saved.original_ensemble_mode,
            saved.original_single_scope,
        ) != (
            candidate.record_hash,
            start.record_hash,
            episode.pack_ref,
            episode.t0_next_ms,
            original.original_final_book,
            original.final_origin,
            original.original_ensemble_mode,
            original.original_single_scope,
        ):
            raise DiscussionRefusedError("DISCUSSION_OPENING_BINDING_REFUSED")
        if saved.original_call_window is not None:
            deadline = deadline_at_exchange(original.forecast_deadline.origin, episode.late_ms)
            window = DiscussionEngine._opening_window(original.original_call_window, deadline)
            if (saved.deadline, saved.original_call_window) != (deadline, window):
                raise DiscussionRefusedError("DISCUSSION_ORIGINAL_WINDOW_REFUSED")

    def _record_opening(
        self,
        candidate: JournalEntry,
        start: JournalEntry,
        episode: Episode,
        *,
        settings_sha256: str | None = None,
    ) -> None:
        if not isinstance(start.record, CycleStartedRecordV3):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_START_REQUIRED")
        original = start.record
        if original.original_settings_sha256 is not None and (
            settings_sha256 != original.original_settings_sha256
            or original.original_ensemble_policy
            != EnsemblePolicySnapshotV1.from_policy(episode.policy)
            or original.original_drift_sigma != episode.drift_sigma
            or original.original_routing is None
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_POLICY_BINDING_REFUSED")
        deadline = deadline_at_exchange(original.forecast_deadline.origin, episode.late_ms)
        window = self._opening_window(original.original_call_window, deadline)
        opened = self.runtime.observe_timing()
        if opened.exchange_ms is None:
            raise DiscussionRefusedError("DISCUSSION_OPENING_TIME_UNAVAILABLE")
        self.runtime.journal.append(
            EpisodeOpenedRecord(
                at_utc_ns=self._utc(),
                cycle_id=episode.cycle_id,
                episode_id=episode.episode_id,
                symbol=episode.symbol,
                pack_sha256=start.record.pack_sha256,
                pack_ref=episode.pack_ref,
                started_record_hash=start.record_hash,
                candidate_record_hash=candidate.record_hash,
                t0_next_ms=episode.t0_next_ms,
                deadline=deadline,
                original_call_window=window,
                opened=opened,
                original_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(episode.policy),
                original_routing=original.original_routing
                if original.original_routing is not None
                else RoutingSnapshotV1.from_routing(self._routing),
                original_drift_sigma=None if settings_sha256 is None else episode.drift_sigma,
                original_settings_sha256=settings_sha256,
                original_final_book=original.original_final_book,
                final_origin=original.final_origin,
                original_ensemble_mode=original.original_ensemble_mode,
                original_single_scope=original.original_single_scope,
            )
        )

    @staticmethod
    def _completed_plan(entries: tuple[JournalEntry, ...], planned: JournalEntry) -> None:
        debits = [
            entry
            for entry in entries
            if isinstance(entry.record, AiDispatchRecordV3)
            and entry.record.planned_record_hash == planned.record_hash
        ]
        if len(debits) != 1:
            raise DiscussionRefusedError("DISCUSSION_PLANNED_NOT_DISPATCHED")
        completed = [
            entry
            for entry in entries
            if isinstance(entry.record, (AiCallRecordV3, AiCallRecordV4))
            and entry.record.dispatch_record_hash == debits[0].record_hash
            and (
                not isinstance(entry.record, AiCallRecordV4)
                or entry.record.dispatch == debits[0].record
            )
        ]
        if len(completed) != 1:
            raise DiscussionRefusedError("DISCUSSION_DELIVERY_UNCERTAIN")

    def _restore_plan(self, plan: AiCallPlannedRecord, key: str) -> None:
        original = self._issued.get(key)
        route = _Route(plan.provider_id, plan.request.account_id, plan.request.model_id)
        if original is None:
            original = _Issued(
                RoleCall(
                    plan.round_no,
                    plan.request.role,
                    plan.provider_id,
                    key,
                    plan.original_deadline.deadline_exch_ms,
                ),
                route,
                {},
                {},
                plan.original_deadline,
            )
            self._issued[key] = original
        if (
            original.route != route
            or original.original_deadline != plan.original_deadline
            or plan.attempt in original.deadlines
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_PLAN_BINDING_REFUSED")
        pack = EvidencePack.model_validate_json(plan.pack_document, strict=True)
        original.contexts[plan.attempt] = prepare_grounded_context(
            plan.provider_id,
            plan.request,
            pack,
            mode=plan.schema_mode,
            symbol=plan.symbol,
            policy=GroundingPolicy(plan.max_entry_deviation),
        )
        original.deadlines[plan.attempt] = plan.original_deadline.deadline_utc_ns

    def _restore_issued(self, entries: tuple[JournalEntry, ...], episode: Episode) -> None:
        live = set(self._issued)
        opening = self._opened(entries, episode.episode_id)
        for entry in entries:
            plan = entry.record
            if not isinstance(plan, AiCallPlannedRecord) or plan.episode_id != episode.episode_id:
                continue
            key = request_id_of(
                episode.episode_id, plan.request.role, plan.provider_id, 0, round_no=plan.round_no
            )
            if key in live:
                continue
            if opening is None or plan.episode_opened_record_hash != opening.record_hash:
                raise DiscussionRefusedError("DISCUSSION_ORIGINAL_OPENING_REQUIRED")
            self._completed_plan(entries, entry)
            self._restore_plan(plan, key)

    def _call_plan(
        self, compiled: CompiledBrainCall | None, issued: _Issued, episode: Episode, attempt: int
    ) -> AiCallPlannedRecord | None:
        opening = self._opened(self._entries(), episode.episode_id)
        if opening is None:
            return None
        if (
            compiled is None
            or issued.original_deadline is None
            or not isinstance(opening.record, EpisodeOpenedRecord)
        ):
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_COMPILER_REQUIRED")
        return compiled.plan(
            provider_id=issued.route.provider_id,
            episode_id=episode.episode_id,
            symbol=episode.symbol,
            round_no=issued.call.round_no,
            attempt=attempt,
            started_record_hash=opening.record.started_record_hash,
            episode_opened_record_hash=opening.record_hash,
            original_deadline=issued.original_deadline,
            at_utc_ns=self._utc(),
        )

    @staticmethod
    def _final_call_hash(entries: tuple[JournalEntry, ...], decision: DecisionRecord) -> str | None:
        vote = decision.outcome.final
        if vote is None:
            return DiscussionEngine._final_refusal_hash(entries, decision)
        matches = []
        for entry in entries:
            row = entry.record
            if not isinstance(row, AiCallRecordV3) or (
                row.episode_id,
                row.role,
                row.result.provider_id,
                row.result.account_id,
                row.check,
            ) != (
                decision.episode_id,
                Role.FINAL,
                vote.provider,
                vote.account_id,
                CheckStatus.PARSED,
            ):
                continue
            logical_id = request_id_of(
                decision.episode_id, Role.FINAL, vote.provider, 0, round_no=row.round_no
            )
            answer = _answer(row).answer
            if (
                logical_id == vote.request_id
                and isinstance(answer, DecisionV1 | DecisionV2)
                and canonical_sha256(structured_view(answer)) == vote.structured_sha256
            ):
                matches.append(entry.record_hash)
        if len(matches) != 1:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED")
        return matches[0]

    def _publish_decision(self, episode: Episode, ended: Ended) -> str:
        entries = self._entries()
        original = decision_record(episode, ended, at_utc_ns=self._utc())
        opening = self._opened(entries, episode.episode_id)
        if opening is None:
            entry = self.runtime.journal.append(original)
            self.runtime.decision_published(entry)
            return entry.record_hash
        opened = opening.record
        if not isinstance(opened, EpisodeOpenedRecord):
            raise DiscussionRefusedError("DISCUSSION_OPENING_BINDING_REFUSED")
        published = self.runtime.observe_timing()
        fields = {
            name: getattr(original, name) for name in DecisionRecord.model_fields if name != "v"
        }
        fields.update(
            at_utc_ns=self._utc(),
            episode_opened_record_hash=opening.record_hash,
            final_call_record_hash=self._final_call_hash(entries, original),
            final_origin=opened.final_origin,
            original_ensemble_mode=opened.original_ensemble_mode,
            published=published,
        )
        record = DecisionRecordV3.model_validate(fields, strict=True)
        entry = self.runtime.journal.append(record)
        self.runtime.decision_published(entry)
        return entry.record_hash

    def _completed_call(
        self, journal_hash: str, request_id: str
    ) -> AiCallRecord | AiCallRecordV3 | AiCallRecordV4:
        entries = {entry.record_hash: entry.record for entry in self._entries()}
        row = entries.get(journal_hash)
        if not isinstance(row, (AiCallRecord, AiCallRecordV3, AiCallRecordV4)) or (
            row.request_id != request_id
        ):
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_CALL_REQUIRED")
        if (
            isinstance(row, AiCallRecordV4)
            and entries.get(row.dispatch_record_hash) != row.dispatch
        ):
            raise DiscussionRefusedError("DISCUSSION_CALL_BINDING_REFUSED")
        return row

    @staticmethod
    def _final_refusal_hash(
        entries: tuple[JournalEntry, ...], decision: DecisionRecord
    ) -> str | None:
        opening = DiscussionEngine._opened(entries, decision.episode_id)
        if opening is None:
            return None
        opened = cast("EpisodeOpenedRecord", opening.record)
        by_hash = {entry.record_hash: (index, entry) for index, entry in enumerate(entries)}
        plans = [
            (index, entry)
            for index, entry in enumerate(entries)
            if isinstance(entry.record, AiCallPlannedRecord)
            and entry.record.episode_id == decision.episode_id
            and entry.record.request.role is Role.FINAL
        ]
        if not plans:
            return None
        # A hop supersedes the prior issued seat, regardless of result arrival order.
        planned_index, planned = plans[-1]
        plan = cast("AiCallPlannedRecord", planned.record)
        if (
            plan.request.cycle_id,
            plan.symbol,
            plan.request.pack_sha256,
            plan.request.pack_ref,
            plan.episode_opened_record_hash,
            plan.started_record_hash,
        ) != (
            decision.cycle_id,
            decision.outcome.symbol,
            opened.pack_sha256,
            opened.pack_ref,
            opening.record_hash,
            opened.started_record_hash,
        ) or by_hash[opening.record_hash][0] >= planned_index:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED")
        debits = [
            (index, entry)
            for index, entry in enumerate(entries)
            if isinstance(entry.record, AiDispatchRecordV3)
            and entry.record.planned_record_hash == planned.record_hash
        ]
        if not debits:
            return None
        if len(debits) != 1:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED")
        dispatched_index, dispatched = debits[0]
        completed = [
            (index, entry)
            for index, entry in enumerate(entries)
            if isinstance(entry.record, (AiCallRecordV3, AiCallRecordV4))
            and entry.record.dispatch_record_hash == dispatched.record_hash
        ]
        if not completed:
            return None
        if len(completed) != 1:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED")
        completed_index, entry = completed[0]
        call = cast("AiCallRecordV3 | AiCallRecordV4", entry.record)
        if not planned_index < dispatched_index < completed_index:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED")
        try:
            original_call_plan(call, dispatched, planned)
        except PoolRefusedError:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_FINAL_CALL_REQUIRED") from None
        # An absent/ordinary terminal completion cannot borrow an older refusal.
        return entry.record_hash if isinstance(call, AiCallRecordV4) else None
