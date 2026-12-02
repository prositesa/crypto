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
from typing import TYPE_CHECKING, Final, Protocol

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.candidates import candidate_plan as gate_plan
from trader.agent.brain.candidates import debate_history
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
from trader.agent.brain.discussion import CalibrationContext, RoundMaterial
from trader.agent.brain.discussion import candidate_plan as forecast_plan
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_context import PreparedGroundedContext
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
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_outputs import Abstain, AdvisorV1, DecisionV1, ForecastV1
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    CalibrationSnapshotRecord,
    CandidateRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleRequestState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DecisionRecord,
    GateVerdict,
    JournalEntry,
    WeightSnapshotRecord,
)
from trader_domain.brain_targets import TARGET_VERSION
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock import Clock

_ROLES: Final = (Role.BULL, Role.BEAR, Role.RISK, Role.FINAL)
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
    ) -> PreparedGroundedContext: ...


@dataclass(frozen=True, slots=True)
class EpisodeLedger:
    """Actual immutable journal rows, with no invented exchange deadlines."""

    dispatches: tuple[AiDispatchRecord, ...]
    answers: tuple[RoleAnswer, ...]


def _answer(row: AiCallRecord) -> RoleAnswer:
    answer: AdvisorV1 | DecisionV1 | None = None
    reason = row.check_reason or row.result.reason
    if row.at_utc_ns > row.deadline_utc_ns or row.result.received_utc_ns > row.deadline_utc_ns:
        reason = BrainReason.LATE
    elif row.check is CheckStatus.PARSED:
        if row.result.output_json is None:
            raise DiscussionRefusedError("DISCUSSION_PARSED_OUTPUT_REQUIRED")
        raw = canonical_bytes(loads_strict(row.result.output_json.encode("utf-8")))
        answer = (
            DecisionV1.model_validate_json(raw)
            if row.role is Role.FINAL
            else AdvisorV1.model_validate_json(raw)
        )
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


def _binding(call: AiCallRecord, debit: AiDispatchRecord) -> bool:
    return (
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
    ) == (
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
    ) and debit.at_utc_ns <= call.at_utc_ns


def _repair_binding(
    row: AiDispatchRecord,
    previous: list[AiDispatchRecord],
    answers: dict[str, AiCallRecord],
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
        if failed is None or failed.check_reason is not BrainReason.INVALID_OUTPUT:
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
    debits: dict[str, AiDispatchRecord] = {}
    answers: dict[str, AiCallRecord] = {}
    scopes: dict[tuple[int, Role, ProviderId], list[AiDispatchRecord]] = {}
    for entry in entries:
        row = entry.record
        if not isinstance(row, (AiDispatchRecord, AiCallRecord)):
            continue
        if row.episode_id != episode_id:
            continue
        if row.purpose is not CallPurpose.DECISION or row.role not in _ROLES:
            raise DiscussionRefusedError("DISCUSSION_FOREIGN_RECORD")
        if isinstance(row, AiDispatchRecord):
            if row.request_id in debits:
                raise DiscussionRefusedError("DISCUSSION_DUPLICATE_DISPATCH")
            key = (row.round_no, row.role, row.provider_id)
            previous = scopes.setdefault(key, [])
            _repair_binding(row, previous, answers)
            debits[row.request_id] = row
            previous.append(row)
        else:
            debit = debits.get(row.request_id)
            if debit is None or not _binding(row, debit):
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
        if not isinstance(row, AiCallRecord) or (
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
        routing: RoleRouting = DEFAULT_ROUTING,
        cleanup_timeout_ms: int = 2000,
    ) -> None:
        if type(policy) is not EnsemblePolicy:
            raise DiscussionRefusedError("DISCUSSION_OWNER_REQUIRED")
        if not all(callable(port) for port in (marks, exchange_ms, load_pack)):
            raise DiscussionRefusedError("DISCUSSION_OWNER_REQUIRED")
        if type(cleanup_timeout_ms) is not int or not 1 <= cleanup_timeout_ms <= _MAX_CLEANUP_MS:
            raise DiscussionRefusedError("DISCUSSION_CLEANUP_POLICY_REQUIRED")
        self._cleanup_timeout_s = cleanup_timeout_ms / 1000
        self.runtime, self.clock = runtime, clock
        self._seats, self._prepare, self._marks = seats, prepare, marks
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

    def _entries(self) -> tuple[JournalEntry, ...]:
        return self.runtime.journal.replay()

    def _utc(self) -> int:
        return _integer(self.clock.now_utc_ns())

    def _open(
        self, entries: tuple[JournalEntry, ...], episode_id: str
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
        plan = gate_plan(entries, candidate.cycle_id, load_pack=self._load, policy=self._policy)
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
            if isinstance(entry.record, (CycleStartedRecord, CycleStartedRecordV2))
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
        prefix = entries[:start_index]
        calibration = next(
            (
                entry
                for entry in reversed(prefix)
                if isinstance(entry.record, CalibrationSnapshotRecord)
            ),
            None,
        )
        weights = next(
            (
                entry.record
                for entry in reversed(prefix)
                if isinstance(entry.record, WeightSnapshotRecord)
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
            and isinstance(calibration.record, CalibrationSnapshotRecord)
            and weights is not None
            else None
        )
        episode = Episode(
            candidate.cycle_id,
            verdict,
            gated.result,
            forecast_plan(forecasts, verdict),
            start.boundary_exch_ms + _PERIOD_MS,
            self._policy,
            calibration=context,
        )
        decisions = [
            entry
            for entry in entries
            if isinstance(entry.record, DecisionRecord) and entry.record.episode_id == episode_id
        ]
        if len(decisions) > 1:
            raise DiscussionRefusedError("DISCUSSION_DUPLICATE_DECISION")
        if decisions:
            row = decisions[0].record
            if not isinstance(row, DecisionRecord):
                raise DiscussionRefusedError("DISCUSSION_DECISION_BINDING_REFUSED")
            if row.outcome.pack_ref != episode.pack_ref or row.at_utc_ns < candidate.at_utc_ns:
                raise DiscussionRefusedError("DISCUSSION_DECISION_BINDING_REFUSED")
            return episode, pack, decisions[0].record_hash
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
        return episode, pack, None

    def _routes(
        self, entries: tuple[JournalEntry, ...]
    ) -> tuple[RoleRouting, dict[ProviderId, SeatState], dict[tuple[Role, ProviderId], _Route]]:
        accounts = AccountBook(entries)
        now = self._utc()
        routes: dict[tuple[Role, ProviderId], _Route] = {}
        states: dict[ProviderId, SeatState] = {}
        chains: dict[Role, tuple[ProviderId, ...]] = {}
        for role in _ROLES:
            for route in self._seats.decision_routes(role):
                key = (role, route.provider_id)
                if key in routes:
                    raise DiscussionRefusedError("DISCUSSION_DUPLICATE_ROUTE")
                activation = accounts.current(route.provider_id, now)
                if activation is None or activation.account_id != route.account_id:
                    raise DiscussionRefusedError("DISCUSSION_ROUTE_ACCOUNT_REFUSED")
                account = accounts.account(route.provider_id, route.account_id)
                if account is None:
                    raise DiscussionRefusedError("DISCUSSION_ROUTE_ACCOUNT_REFUSED")
                routes[key] = _Route(route.provider_id, route.account_id, route.model_id)
                states[route.provider_id] = SeatState(ready=True, plan=account.plan)
            chains[role] = tuple(
                provider
                for provider in self._routing.chains.get(role, ())
                if (role, provider) in routes
            )
        return RoleRouting(chains), states, routes

    def _board(
        self, entries: tuple[JournalEntry, ...], episode: Episode
    ) -> tuple[tuple[RoleCall, ...], tuple[RoleAnswer, ...]]:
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
                held.append(
                    RoleAnswer(
                        answer.role,
                        answer.provider,
                        answer.account_id,
                        key,
                        answer.pack_ref,
                        answer.answer,
                        answer.reason,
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
    ) -> tuple[PreparedGroundedContext, BrainCallRequest]:
        if self._prepare is None:
            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")
        copied_pack = type(pack).model_validate(pack.model_dump(mode="python"), strict=True)
        context = self._prepare(
            issued.route,
            episode,
            order.call,
            order.material,
            copied_pack,
            deadline,
            attempt,
            repair_message,
        )
        if type(context) is not PreparedGroundedContext:
            raise DiscussionRefusedError("DISCUSSION_PREPARED_CONTEXT_REQUIRED")
        request = context.outbound_request()
        if type(request) is not BrainCallRequest:
            raise DiscussionRefusedError("DISCUSSION_ORIGINAL_REQUEST_REQUIRED")
        request = BrainCallRequest.model_validate(
            {name: getattr(request, name) for name in BrainCallRequest.model_fields}, strict=True
        )
        call, route = order.call, issued.route
        schema = "brain.decision.v1" if call.role is Role.FINAL else "brain.advisor.v1"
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
        return context, request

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

    def _call_deadline(self, issued: _Issued, order: CallOrder, attempt: int) -> int | None:
        remaining_ms = order.call.deadline_ms - _integer(self._exchange())
        deadline = issued.deadlines.get(0)
        if remaining_ms < 0 or (deadline is not None and self._utc() > deadline):
            if attempt == 0:
                raise DiscussionRefusedError("DISCUSSION_CALL_DEADLINE_ELAPSED")
            return None
        return (
            deadline if deadline is not None else _integer(self._utc() + remaining_ms * _NS_PER_MS)
        )

    async def _attempt(
        self,
        issued: _Issued,
        order: CallOrder,
        episode: Episode,
        pack: EvidencePack,
        attempt: int,
        repair_message: str | None,
    ) -> str | None:
        deadline = self._call_deadline(issued, order, attempt)
        if deadline is None:
            return None
        context, request = self._context(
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
                )
            )
        except RuntimeRefusedError as error:
            self._submission_holds.add(order.call.request_id)
            raise DiscussionRefusedError(error.code) from error
        except BaseException:
            self._submission_holds.add(order.call.request_id)
            raise
        try:
            async with asyncio.timeout(max(0, deadline - self._utc()) / NS_PER_S):
                receipt = await asyncio.shield(future)
        except RuntimeRefusedError as error:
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
        entry = next(
            (entry for entry in self._entries() if entry.record_hash == receipt.journal_hash), None
        )
        if entry is None or not isinstance(entry.record, AiCallRecord):
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_CALL_REQUIRED")
        row = entry.record
        if row.request_id != request.request_id:
            raise DiscussionRefusedError("DISCUSSION_ACTUAL_CALL_REQUIRED")
        if self._completion_late(issued, episode):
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
            entry.record.request_id for entry in entries if isinstance(entry.record, AiCallRecord)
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

    async def run(self, episode_id: str) -> EpisodeRun:
        """Reserve this event-loop owner without waiting behind another episode."""
        if self._running:
            return EpisodeRun(None, "DISCUSSION_BUSY")
        self._running = True
        try:
            try:
                return await self._run(episode_id)
            except DiscussionRefusedError as error:
                return EpisodeRun(None, error.code)
        finally:
            self._running = False

    def _check_holds(self) -> None:
        if self._submission_holds:
            raise DiscussionRefusedError("DISCUSSION_SUBMISSION_UNCONFIRMED")
        if self.cleanup_debt:
            raise DiscussionRefusedError("DISCUSSION_CLEANUP_UNCONFIRMED")

    async def _run(self, episode_id: str) -> EpisodeRun:
        entries = self._entries()
        episode, pack, completed = self._open(entries, episode_id)
        if completed is not None:
            return EpisodeRun(completed, None)
        self._check_holds()
        self._board(entries, episode)  # Refuse unknown prior dispatch before any call.
        if self._prepare is None:
            raise DiscussionRefusedError("DISCUSSION_CONTEXT_OWNER_UNAVAILABLE")
        while True:
            entries = self._entries()
            calls, answers = self._board(entries, episode)
            routing, states, routes = self._routes(entries)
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
                    isinstance(entry.record, DecisionRecord)
                    and entry.record.episode_id == episode_id
                    for entry in latest
                ):
                    raise DiscussionRefusedError("DISCUSSION_CONCURRENT_DECISION")
                record = decision_record(episode, current, at_utc_ns=self._utc())
                return EpisodeRun(self.runtime.journal.append(record).record_hash, None)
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
