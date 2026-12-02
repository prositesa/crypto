"""B8 Core forecast cycle policy and orchestration.

Only the native composition owner supplies clock/pack/request contexts. Data
objects here grant no peer, charter, release, account or trading authority.
"""

from __future__ import annotations

import asyncio
import heapq
import re
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.discussion import late_deadline_ms
from trader.agent.brain.ensemble_modes import (
    EnsembleModeHold,
    EnsembleSelection,
    select_ensemble_mode,
)
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import CompiledBrainCall
from trader.agent.brain.routing import DISCUSSION_SEAT_ROLES, decision_seat_state
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader.agent.brain.timing import deadline_at_exchange
from trader_domain.brain_catalog import Role
from trader_domain.brain_context import PreparedGroundedContext
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_ids import MAX_ATTEMPT, MAX_INT64, cycle_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Abstain, ForecastV1, Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AbortReason,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    CheckStatus,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CyclePolicySnapshotV1,
    CycleRequestFinish,
    CycleRequestState,
    CycleSkippedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    EnsemblePolicySnapshotV1,
    ForecastCall,
    JournalEntry,
    OriginalDeadlineV1,
    OriginalSingleScopeV1,
    PredictionRecord,
    RoutingSnapshotV1,
)
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallOutcome, CallPurpose
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from decimal import Decimal

    from trader.agent.brain.baselines import BaselineBook, CapturedBaselinePack
    from trader.agent.brain.routing import ForecastPreparer, ForecastRoute
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_invocation import OriginalCallWindowV1
    from trader_domain.brain_records import (
        ExchangeTimingV1,
        FinalDecisionOrigin,
        OriginalEnsembleMode,
    )
    from trader_domain.clock import Clock
    from trader_domain.risk_intent import RiskBook

_CYCLE_PERIOD_MS = 900_000
_MS_PER_S = 1000
_MAX_SYMBOLS = 8
_MIN_SYMBOL_CHARS = 2
_MAX_SYMBOL_CHARS = 32
_MIN_OFFSET_S = 5
_MAX_OFFSET_S = 120
_MIN_DEADLINE_S = 120
_MAX_DEADLINE_S = 600
_HORIZONS = frozenset({900, 3600, 14400})
_V1_HORIZONS = frozenset({3600, 14400})
_SYMBOL = re.compile(r"^[A-Z0-9]{2,32}$")


def _single_scope(selection: EnsembleSelection) -> OriginalSingleScopeV1 | None:
    if selection.single_provider is None:
        return None
    (forecast,) = selection.forecast_routes
    return OriginalSingleScopeV1(
        provider_id=forecast.provider_id,
        account_id=forecast.account_id,
        activation_sha256=forecast.activation_sha256,
        context_generation=forecast.context_generation,
        forecast_model_id=forecast.model_id,
        role_models=tuple(
            sorted(
                (
                    (role, route.model_id)
                    for role, seats in selection.decision_routes.items()
                    for route in seats
                ),
                key=lambda row: row[0].value,
            )
        ),
    )


class CycleRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise CycleRefusedError("CYCLE_POLICY_REFUSED")
    return value


def _native_boolean(value: object) -> bool:
    if type(value) is not bool:
        raise CycleRefusedError("CYCLE_POLICY_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class CyclePolicy:
    enabled: bool
    symbols: tuple[str, ...]
    cycle_offset_s: int
    forecast_deadline_s: int
    horizons_s: tuple[int, ...]
    max_repair: int
    cadence_s: int = _CYCLE_PERIOD_MS // _MS_PER_S
    original_ensemble_policy: EnsemblePolicySnapshotV1 | None = None
    original_routing: RoutingSnapshotV1 | None = None
    original_drift_sigma: Decimal | None = None
    original_settings_sha256: str | None = None
    original_final_book: RiskBook | None = None
    final_origin: FinalDecisionOrigin | None = None
    original_ensemble_mode: OriginalEnsembleMode | None = None
    original_single_scope: OriginalSingleScopeV1 | None = None
    original_configured_ensemble_policy: EnsemblePolicySnapshotV1 | None = None

    def __post_init__(self) -> None:
        _native_boolean(self.enabled)
        _integer(self.max_repair, 0, MAX_ATTEMPT)
        _integer(self.cadence_s, 300, 86400)
        if type(self.symbols) is not tuple or not 1 <= len(self.symbols) <= _MAX_SYMBOLS:
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        if any(
            type(symbol) is not str
            or not _MIN_SYMBOL_CHARS <= len(symbol) <= _MAX_SYMBOL_CHARS
            or _SYMBOL.fullmatch(symbol) is None
            for symbol in self.symbols
        ):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        if len(set(self.symbols)) != len(self.symbols):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        _integer(self.cycle_offset_s, _MIN_OFFSET_S, _MAX_OFFSET_S)
        _integer(self.forecast_deadline_s, _MIN_DEADLINE_S, _MAX_DEADLINE_S)
        if (
            type(self.horizons_s) is not tuple
            or not self.horizons_s
            or any(type(h) is not int or h not in _HORIZONS for h in self.horizons_s)
            or self.horizons_s != tuple(sorted(set(self.horizons_s)))
        ):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")

    def require_forecast_v1(self) -> None:
        if not set(self.horizons_s) <= _V1_HORIZONS:
            raise CycleRefusedError("FORECAST_HORIZON_CAPABILITY_UNAVAILABLE")


def _exchange_ms(value: object) -> int:
    return _integer(value, 0, MAX_INT64)


@dataclass(frozen=True, slots=True)
class CycleRun:
    cycle_id: str
    state: str
    prediction_ids: tuple[str, ...]
    decision_record_hashes: tuple[str, ...] = ()
    handoff_reason: str | None = None


type _AttemptOutcome = tuple[CycleRequestFinish, tuple[str, ...], bool, str | None]
type _ProviderOutcome = tuple[tuple[CycleRequestFinish, ...], tuple[str, ...], bool]
type CycleHandoffResult = tuple[tuple[str, ...], str | None]
type CycleHandoff = Callable[[str], Awaitable[CycleHandoffResult]]


class BrainCycleEngine:
    """Actual forecast orchestration over the held Core runtime/journal/pack owner.

    Ports are trusted composition seams, not proof of native source or charter.
    A missing SI6 preparer refuses before any call. Runtime rechecks admission;
    this engine never fabricates an AI_CALL or provider ABSTAIN for a refusal.
    """

    def __init__(  # noqa: PLR0913 -- Existing cycle borrows the same baseline book and synchronous capture port.
        self,
        runtime: BrainRuntime,
        clock: Clock,
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        exchange_ms: Callable[[], int],
        policy: Callable[[], CyclePolicy],
        prepare: ForecastPreparer | None,
        pool: ForecastPool | None = None,
        baselines: BaselineBook | None = None,
        capture_baseline: Callable[[int, CyclePolicy], CapturedBaselinePack] | None = None,
        capture_handoff: Callable[[CyclePolicy], CycleHandoff] | None = None,
    ) -> None:
        if type(runtime) is not BrainRuntime or not all(
            callable(p) for p in (build_pack, exchange_ms, policy)
        ):
            raise CycleRefusedError("CYCLE_OWNER_REQUIRED")
        if pool is not None and type(pool) is not ForecastPool:
            raise CycleRefusedError("NATIVE_FORECAST_POOL_REQUIRED")
        self.pool = pool
        self.baselines, self._capture_baseline = baselines, capture_baseline
        self._capture_handoff = capture_handoff
        self._handoff_active = False
        self._operation: asyncio.Task[object] | None = None
        self.runtime, self.clock = runtime, clock
        self._build, self._exchange, self._policy, self._prepare = (
            build_pack,
            exchange_ms,
            policy,
            prepare,
        )
        self._running = False
        self._idle = asyncio.Event()
        self._idle.set()
        self._requests: set[str] = set()
        self._batch: list[asyncio.Task[_ProviderOutcome]] = []
        self._attempts: dict[str, tuple[ForecastRoute, int]] = {}
        self._open: tuple[str, str, str, tuple[ForecastRoute, ...]] | None = None
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._closing_task: asyncio.Task[None] | None = None
        self._closed = False
        self._heap: list[tuple[int, int]] = []
        self._last_exchange_ms: int | None = None
        self.last_refusal: str | None = None
        self._original_timing = False

    def bind_original_timing(self) -> None:
        """Production opts into original records before this engine begins activity."""
        if (
            self._running
            or self._task is not None
            or self._open is not None
            or self._batch
            or self._closed
        ):
            raise CycleRefusedError("ORIGINAL_TIMING_BINDING_REFUSED")
        if self.pool is None:
            raise CycleRefusedError("ORIGINAL_POOL_POLICY_REQUIRED")
        self._original_timing = True

    def _entries(self) -> tuple[JournalEntry, ...]:
        return self.runtime.journal.replay()

    def _utc(self) -> int:
        return _integer(self.clock.now_utc_ns(), 0, MAX_INT64)

    def recover(self) -> None:
        """Close durably open cycles as CRASH, never replay their model calls."""
        starts: dict[
            str,
            tuple[JournalEntry, CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3],
        ] = {}
        closed = set()
        prefix: list[JournalEntry] = []
        for entry in self._entries():
            row = entry.record
            if isinstance(row, (CycleStartedRecord, CycleStartedRecordV2, CycleStartedRecordV3)):
                if row.cycle_id in starts:
                    raise CycleRefusedError("DUPLICATE_CYCLE_START")
                starts[row.cycle_id] = (entry, row)
            elif type(row) is CycleFinishedRecord:
                start = starts.get(row.cycle_id)
                if (
                    start is None
                    or row.cycle_id in closed
                    or row.started_record_hash != start[0].record_hash
                    or row.pack_sha256 != start[1].pack_sha256
                ):
                    raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
                self._check_finished(row, start[1], tuple(prefix))
                closed.add(row.cycle_id)
            elif type(row) is CycleAbortedRecord:
                if row.cycle_id not in starts or row.cycle_id in closed:
                    raise CycleRefusedError("CYCLE_ABORT_BINDING_REFUSED")
                closed.add(row.cycle_id)
            prefix.append(entry)
        for cycle_id in sorted(set(starts) - closed):
            self.runtime.journal.append(
                CycleAbortedRecord(
                    at_utc_ns=self._utc(), cycle_id=cycle_id, reason=AbortReason.CRASH
                )
            )

        if self.pool is not None:
            self.pool.recover()

    @staticmethod
    def _check_repair_origin(
        outcome: CycleRequestFinish,
        start: CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3,
        prefix: tuple[JournalEntry, ...],
    ) -> None:
        original_id = request_id_of(start.cycle_id, Role.FORECASTER, outcome.provider_id, 0)
        originals = [
            (i, e.record)
            for i, e in enumerate(prefix)
            if isinstance(e.record, (AiCallRecord, AiCallRecordV3))
            and e.record.request_id == original_id
        ]
        if len(originals) != 1:
            raise CycleRefusedError("CYCLE_REPAIR_ORIGIN_REFUSED")
        position, original = originals[0]
        if (
            original.result.outcome is not CallOutcome.OK
            or original.check is not CheckStatus.ABSTAIN
            or original.check_reason is not BrainReason.INVALID_OUTPUT
            or not original.check_message
            or original.pack_sha256 != start.pack_sha256
        ):
            raise CycleRefusedError("CYCLE_REPAIR_ORIGIN_REFUSED")
        if any(
            i <= position
            for i, e in enumerate(prefix)
            if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV3))
            and e.record.request_id == outcome.request_id
        ):
            raise CycleRefusedError("CYCLE_REPAIR_ORIGIN_REFUSED")

    def _check_finished(
        self,
        row: CycleFinishedRecord,
        start: CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3,
        prefix: tuple[JournalEntry, ...],
    ) -> None:
        if {r.provider_id for r in row.requests if r.attempt == 0} != set(start.providers):
            raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
        by_hash = {entry.record_hash: entry.record for entry in prefix}
        calls = {
            e.record_hash: e.record
            for e in prefix
            if isinstance(e.record, (AiCallRecord, AiCallRecordV3, AiCallRecordV4))
        }
        debits = {
            e.record.request_id: e.record
            for e in prefix
            if isinstance(e.record, (AiDispatchRecord, AiDispatchRecordV3))
        }
        result_ids = set()
        for outcome in row.requests:
            if outcome.attempt:
                self._check_repair_origin(outcome, start, prefix)
            debit = debits.get(outcome.request_id)
            if outcome.state is CycleRequestState.RESULT_RECORDED:
                call = calls.get(outcome.result_record_hash or "")
                declared: (
                    AiDispatchRecord | AiDispatchRecordV3 | AiCallRecord | AiCallRecordV3 | None
                )
                identity: tuple[ProviderId, str, str] | None
                if isinstance(call, AiCallRecordV4):
                    if (
                        call.dispatch != debit
                        or by_hash.get(call.dispatch_record_hash) != call.dispatch
                    ):
                        raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
                    declared = call.dispatch
                    identity = (
                        call.dispatch.provider_id,
                        call.dispatch.account_id,
                        call.dispatch.model_id,
                    )
                else:
                    declared = call
                    identity = (
                        (call.result.provider_id, call.result.account_id, call.result.model)
                        if call is not None
                        else None
                    )
                if (
                    declared is None
                    or debit is None
                    or declared.request_id != outcome.request_id
                    or declared.cycle_id != start.cycle_id
                    or declared.role is not Role.FORECASTER
                    or declared.purpose is not CallPurpose.DECISION
                    or declared.pack_sha256 != start.pack_sha256
                    or declared.pack_ref != start.pack_ref
                    or debit.pack_sha256 != start.pack_sha256
                    or debit.provider_id is not outcome.provider_id
                    or identity != (outcome.provider_id, debit.account_id, debit.model_id)
                ):
                    raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
                result_ids.add(outcome.request_id)
            elif (outcome.state is CycleRequestState.DELIVERY_UNKNOWN) != (debit is not None):
                raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
        predictions = [
            e.record
            for e in prefix
            if type(e.record) is PredictionRecord and e.record.cycle_id == start.cycle_id
        ]
        if tuple(sorted(p.prediction_id for p in predictions)) != row.prediction_ids:
            raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
        if any(
            p.request_id not in result_ids
            or p.pack_ref != start.pack_ref
            or p.symbol not in start.symbols
            for p in predictions
        ):
            raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")

    def _skip(
        self, cycle_id: str, boundary: int, symbol: str | None, codes: tuple[str, ...]
    ) -> None:
        self.runtime.journal.append(
            CycleSkippedRecord(
                at_utc_ns=self._utc(),
                cycle_id=cycle_id,
                boundary_exch_ms=boundary,
                symbol=symbol,
                reason_codes=tuple(sorted(set(codes))),
            )
        )

    def _request_end(
        self, route: ForecastRoute, request_id: str, *, attempt: int, reason: str
    ) -> CycleRequestFinish:
        debit = None
        for entry in self._entries():
            row = entry.record
            if (
                isinstance(row, (AiCallRecord, AiCallRecordV3, AiCallRecordV4))
                and row.request_id == request_id
            ):
                return CycleRequestFinish(
                    provider_id=route.provider_id,
                    request_id=request_id,
                    attempt=attempt,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=entry.record_hash,
                    reason_code=reason,
                )
            if (
                isinstance(row, (AiDispatchRecord, AiDispatchRecordV3))
                and row.request_id == request_id
            ):
                debit = row
        return CycleRequestFinish(
            provider_id=route.provider_id,
            request_id=request_id,
            attempt=attempt,
            state=CycleRequestState.LOCAL_REFUSAL
            if debit is None
            else CycleRequestState.DELIVERY_UNKNOWN,
            result_record_hash=None,
            reason_code=reason,
        )

    def _original_request(
        self,
        context: PreparedGroundedContext,
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline: int,
        attempt: int,
        repair_message: str | None,
    ) -> BrainCallRequest:
        if type(context) is not PreparedGroundedContext:
            raise CycleRefusedError("NATIVE_PREPARED_CONTEXT_REQUIRED")
        request = context.outbound_request()
        if type(request) is not BrainCallRequest:
            raise CycleRefusedError("NATIVE_V1_REQUEST_REQUIRED")
        request = BrainCallRequest.model_validate(
            {name: getattr(request, name) for name in BrainCallRequest.model_fields}, strict=True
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
            request_id_of(cycle_id, Role.FORECASTER, route.provider_id, attempt),
            cycle_id,
            Role.FORECASTER,
            CallPurpose.DECISION,
            "brain.forecast.v1",
            route.account_id,
            route.model_id,
            pack.content_sha256(),
            pack.pack_ref,
            deadline,
        ):
            raise CycleRefusedError("ORIGINAL_FORECAST_CONTEXT_REFUSED")
        view = context.inspection()
        if (
            view.provider_id != route.provider_id.value
            or view.market_pack_sha256 != pack.content_sha256()
        ):
            raise CycleRefusedError("ORIGINAL_FORECAST_CONTEXT_REFUSED")
        if attempt and (
            not repair_message
            or (
                repair_message not in request.user_text
                and repair_message not in request.system_text
            )
        ):
            raise CycleRefusedError("REPAIR_MESSAGE_BINDING_REFUSED")
        return request

    def _prepared_context(
        self,
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline: int,
        attempt: int,
        repair_message: str | None,
    ) -> tuple[PreparedGroundedContext, CompiledBrainCall | None]:
        if self._prepare is None:
            raise CycleRefusedError("CONTEXT_OWNER_UNAVAILABLE")
        # Separate native data snapshots prevent a preparer from mutating the
        # held original binding. This does not grant it any origin authority.
        supplied_pack = EvidencePack.model_validate(pack.model_dump(mode="python"), strict=True)
        prepared = self._prepare(
            replace(route), cycle_id, supplied_pack, deadline, attempt, repair_message
        )
        if isinstance(prepared, CompiledBrainCall):
            return prepared.prepared, prepared
        return prepared, None

    def _remaining_ns(self, deadline: int) -> int:
        remaining = deadline - self._utc()
        if remaining < 0:
            raise TimeoutError
        return remaining

    def _actual_call(
        self, digest: str, request_id: str
    ) -> tuple[JournalEntry, AiCallRecord | AiCallRecordV3 | AiCallRecordV4]:
        entry = next((entry for entry in self._entries() if entry.record_hash == digest), None)
        if (
            entry is None
            or not isinstance(entry.record, (AiCallRecord, AiCallRecordV3, AiCallRecordV4))
            or entry.record.request_id != request_id
        ):
            raise CycleRefusedError("ACTUAL_CALL_RECORD_REQUIRED")
        if isinstance(entry.record, AiCallRecordV4) and not any(
            original.record_hash == entry.record.dispatch_record_hash
            and original.record == entry.record.dispatch
            for original in self._entries()
        ):
            raise CycleRefusedError("ACTUAL_CALL_RECORD_REQUIRED")
        return entry, entry.record

    def _receipt_exchange(self, row: AiCallRecord | AiCallRecordV3) -> int:
        if isinstance(row, AiCallRecordV3):
            if row.received.exchange_ms is None:
                raise CycleRefusedError("ORIGINAL_CORE_RECEIPT_REQUIRED")
            return row.received.exchange_ms
        return _exchange_ms(self._exchange())

    def _call_plan(self, compiled: CompiledBrainCall | None, job: BrainJob) -> BrainJob:
        if not self._original_timing:
            return job
        if compiled is None:
            raise CycleRefusedError("ORIGINAL_COMPILER_REQUIRED")
        starts = [
            entry
            for entry in self._entries()
            if isinstance(entry.record, CycleStartedRecordV3)
            and entry.record.cycle_id == job.request.cycle_id
        ]
        if len(starts) != 1 or not isinstance(starts[0].record, CycleStartedRecordV3):
            raise CycleRefusedError("ORIGINAL_CYCLE_START_REQUIRED")
        return replace(
            job,
            plan=compiled.plan(
                provider_id=job.provider_id,
                episode_id=None,
                symbol=None,
                round_no=0,
                attempt=job.attempt,
                started_record_hash=starts[0].record_hash,
                episode_opened_record_hash=None,
                original_deadline=starts[0].record.forecast_deadline,
                at_utc_ns=self._utc(),
            ),
        )

    async def _attempt(
        self,
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline: int,
        attempt: int,
        repair_message: str | None,
    ) -> _AttemptOutcome:
        route = replace(route)
        request_id = request_id_of(cycle_id, Role.FORECASTER, route.provider_id, attempt)
        self._attempts[request_id] = (route, attempt)
        predictions: list[str] = []
        try:
            context, compiled = self._prepared_context(
                route, cycle_id, pack, deadline, attempt, repair_message
            )
            request = self._original_request(
                context, route, cycle_id, pack, deadline, attempt, repair_message
            )
            call_pack = (
                pack
                if compiled is None
                else EvidencePack.model_validate_json(compiled.original_pack_document, strict=True)
            )
            if call_pack.content_sha256() != pack.content_sha256():
                raise CycleRefusedError("ORIGINAL_FORECAST_CONTEXT_REFUSED")  # noqa: TRY301 -- Actual prepared pack binding before admission.
            self._requests.add(request_id)
            future = self.runtime.submit(
                self._call_plan(
                    compiled,
                    BrainJob(
                        route.provider_id,
                        request,
                        None,
                        None,
                        0,
                        attempt,
                        call_pack,
                        None,
                        InvocationIntent.forecast(),
                    ),
                )
            )
            remaining = self._remaining_ns(deadline)
            async with asyncio.timeout(remaining / NS_PER_S):
                receipt = await future
            entry, row = self._actual_call(receipt.journal_hash, request_id)
            if isinstance(row, AiCallRecordV4):
                self._requests.discard(request_id)
                return (
                    CycleRequestFinish(
                        provider_id=route.provider_id,
                        request_id=request_id,
                        attempt=attempt,
                        state=CycleRequestState.RESULT_RECORDED,
                        result_record_hash=entry.record_hash,
                        reason_code=BrainReason.INVALID_OUTPUT.value,
                    ),
                    (),
                    True,
                    None,
                )
            parsed = context.validate_result(row.result)
            if isinstance(row, AiCallRecordV3) and row.check is CheckStatus.ABSTAIN:
                parsed = Abstain(
                    row.check_reason or BrainReason.STALE_RESPONSE,
                    row.check_message or "Original Core receipt refused",
                )
            if type(parsed) is Parsed and type(parsed.answer) is ForecastV1:
                call = ForecastCall(
                    cycle_id,
                    request_id,
                    route.provider_id,
                    route.account_id,
                    route.model_id,
                    Role.FORECASTER,
                    pack.pack_ref,
                    pack.as_of_exch_ms,
                    self._receipt_exchange(row),
                )
                for forecast in parsed.answer.forecasts:
                    native = PredictionRecord.of_row(forecast, call, at_utc_ns=self._utc())
                    self.runtime.journal.append(native)
                    predictions.append(native.prediction_id)
            finish = CycleRequestFinish(
                provider_id=route.provider_id,
                request_id=request_id,
                attempt=attempt,
                state=CycleRequestState.RESULT_RECORDED,
                result_record_hash=entry.record_hash,
                reason_code=None
                if type(parsed) is Parsed
                else parsed.reason.value
                if type(parsed) is Abstain
                else "CORE.NO_USABLE_FORECAST",
            )
            self._requests.discard(request_id)
            return finish, tuple(predictions), True, self._repair_message(parsed, row, attempt)
        except (
            CycleRefusedError,
            RuntimeRefusedError,
            GroundingContractError,
            ValueError,
            OSError,
            TimeoutError,
        ):
            with suppress(OSError, RuntimeError):
                await self.runtime.cancel(request_id)
            finish = self._request_end(
                route, request_id, attempt=attempt, reason="CORE.FORECAST_REFUSED"
            )
            self._requests.discard(request_id)
            return finish, tuple(predictions), finish.state is CycleRequestState.LOCAL_REFUSAL, None

    @staticmethod
    def _repair_message(
        parsed: Parsed | Abstain, row: AiCallRecord | AiCallRecordV3, attempt: int
    ) -> str | None:
        # Core's actual recorded check and original-context parser must agree.
        # Provider-reported refusals, QUOTA/STALE/LATE and ambiguous/ungrounded
        # output never become repair permission.
        if (
            attempt
            or type(parsed) is not Abstain
            or parsed.reason is not BrainReason.INVALID_OUTPUT
            or row.result.outcome is not CallOutcome.OK
            or row.check is not CheckStatus.ABSTAIN
            or row.check_reason is not BrainReason.INVALID_OUTPUT
            or row.check_message != parsed.message
        ):
            return None
        return parsed.message

    def _repair_available(self, deadline: int) -> bool:
        try:
            if self._remaining_ns(deadline) == 0:
                return False
        except TimeoutError:
            return False
        # This is the existing actual settings owner, not a caller enable flag.
        # Unknown materialization must refuse all Brain admission as in C5.
        try:
            policy = self._current_policy()
        except (RuntimeError, ValueError, OSError):
            self.runtime.refuse_configuration()
            return False
        return policy.enabled and policy.max_repair == MAX_ATTEMPT

    async def _one(
        self, route: ForecastRoute, cycle_id: str, pack: EvidencePack, deadline: int
    ) -> _ProviderOutcome:
        first = await self._attempt(route, cycle_id, pack, deadline, 0, None)
        if first[3] is None or not self._repair_available(deadline):
            return (first[0],), first[1], first[2]
        repaired = await self._attempt(route, cycle_id, pack, deadline, 1, first[3])
        return (first[0], repaired[0]), (*first[1], *repaired[1]), first[2] and repaired[2]

    def _cycle_deadline(self, boundary: int, now: int, policy: CyclePolicy) -> int:
        due = boundary + policy.cycle_offset_s * _MS_PER_S
        end = due + policy.forecast_deadline_s * _MS_PER_S
        if boundary % (policy.cadence_s * _MS_PER_S) or not due <= now <= end:
            raise CycleRefusedError("CYCLE_EXCHANGE_WINDOW_REFUSED")
        return _integer(self._utc() + (end - now) * 1_000_000, 0, MAX_INT64)

    def _original_deadline(
        self, boundary: int, policy: CyclePolicy, observed: ExchangeTimingV1 | None = None
    ) -> OriginalDeadlineV1:
        if observed is None:
            observed = self.runtime.observe_timing()
        if observed.exchange_ms is None or observed.observation is None:
            raise CycleRefusedError("ORIGINAL_EXCHANGE_TIMING_REQUIRED")
        due = boundary + policy.cycle_offset_s * _MS_PER_S
        end = due + policy.forecast_deadline_s * _MS_PER_S
        if boundary % (policy.cadence_s * _MS_PER_S) or not due <= observed.exchange_ms <= end:
            raise CycleRefusedError("CYCLE_EXCHANGE_WINDOW_REFUSED")
        return deadline_at_exchange(observed, end)

    def _start_record(
        self,
        cycle_id: str,
        boundary: int,
        pack: EvidencePack,
        routes: tuple[ForecastRoute, ...],
        policy: CyclePolicy,
        original: OriginalDeadlineV1 | None = None,
        *,
        original_call_window: OriginalCallWindowV1 | None = None,
    ) -> JournalEntry:
        native_start = CycleStartedRecord(
            at_utc_ns=self._utc(),
            cycle_id=cycle_id,
            boundary_exch_ms=boundary,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=tuple(sorted(row.symbol for row in pack.symbols)),
            providers=tuple(
                sorted(
                    (route.provider_id for route in routes),
                    key=lambda provider: provider.value,
                )
            ),
        )
        start_record: CycleStartedRecord | CycleStartedRecordV2 | CycleStartedRecordV3 = (
            native_start
        )
        if self.pool is not None:
            fields = {
                name: getattr(native_start, name)
                for name in CycleStartedRecord.model_fields
                if name != "v"
            }
            fields.update(horizons_s=policy.horizons_s, pool_min_ok=self.pool.minimum_ok())
            start_record = CycleStartedRecordV2.model_validate(fields, strict=True)
            if original is not None:
                started = self.runtime.observe_timing()
                fields.update(
                    at_utc_ns=self._utc(),
                    started=started,
                    forecast_deadline=original,
                    original_call_window=original_call_window,
                    original_cycle_policy=CyclePolicySnapshotV1(
                        enabled=policy.enabled,
                        symbols=policy.symbols,
                        cycle_offset_s=policy.cycle_offset_s,
                        forecast_deadline_s=policy.forecast_deadline_s,
                        horizons_s=policy.horizons_s,
                        max_repair=policy.max_repair,
                        cadence_s=policy.cadence_s,
                    ),
                    original_ensemble_policy=policy.original_ensemble_policy,
                    original_routing=policy.original_routing,
                    original_drift_sigma=policy.original_drift_sigma,
                    original_settings_sha256=policy.original_settings_sha256,
                    original_final_book=policy.original_final_book,
                    final_origin=policy.final_origin,
                    original_ensemble_mode=policy.original_ensemble_mode,
                    original_single_scope=policy.original_single_scope,
                    original_configured_ensemble_policy=policy.original_configured_ensemble_policy,
                )
                start_record = CycleStartedRecordV3.model_validate(fields, strict=True)
        return self.runtime.journal.append(start_record)

    def _capture_timed_operation(
        self, boundary: int, policy: CyclePolicy
    ) -> tuple[OriginalDeadlineV1, OriginalCallWindowV1]:
        owner = self.runtime._invocations  # noqa: SLF001 -- The original Runtime retains this publisher/clock.
        if owner is None:
            raise CycleRefusedError("ORIGINAL_CLOCK_OWNER_REQUIRED")
        forecast: OriginalDeadlineV1 | None = None

        def create() -> OriginalDeadlineV1:
            nonlocal forecast
            forecast = self._original_deadline(boundary, policy)
            if self._capture_handoff is None or policy.original_configured_ensemble_policy is None:
                return forecast
            discussion_end = late_deadline_ms(boundary + policy.cadence_s * _MS_PER_S)
            if discussion_end <= forecast.deadline_exch_ms:
                return forecast
            return deadline_at_exchange(forecast.origin, discussion_end)

        try:
            _operation, window = owner.capture_original_call_window(
                create, observe=self.runtime.observe_timing
            )
        except RuntimeRefusedError as error:
            if error.code not in {
                "ORIGINAL_CLOCK_OWNER_REQUIRED",
                "ACCOUNT_CONTEXT_UNAVAILABLE",
            }:
                raise
            raise CycleRefusedError(error.code) from error
        if forecast is None:
            raise CycleRefusedError("ORIGINAL_EXCHANGE_TIMING_REQUIRED")
        return forecast, window

    def _boundary_deadline(
        self, boundary: int, policy: CyclePolicy, captured: CapturedBaselinePack | None = None
    ) -> tuple[int, int, OriginalDeadlineV1 | None]:
        if captured is not None and captured.captured.exchange_ms is not None:
            original = self._original_deadline(boundary, policy, captured.captured)
            return (
                captured.as_of_exch_ms,
                original.deadline_utc_ns,
                original if self._original_timing else None,
            )
        if self._original_timing:
            original = self._original_deadline(boundary, policy)
            now = original.origin.exchange_ms
            if now is None:
                raise CycleRefusedError("ORIGINAL_EXCHANGE_TIMING_REQUIRED")
            return now, original.deadline_utc_ns, original
        now = self._now_exchange()
        return now, self._cycle_deadline(boundary, now, policy), None

    def _mode_at_boundary(
        self, policy: CyclePolicy, forecasts: tuple[ForecastRoute, ...]
    ) -> tuple[CyclePolicy, tuple[ForecastRoute, ...], str | None]:
        mode = policy.original_ensemble_mode
        if mode is None:
            return policy, forecasts, None
        if policy.original_routing is None or policy.original_ensemble_policy is None:
            return policy, (), "ENSEMBLE_ORIGINAL_POLICY_UNAVAILABLE"
        decisions = {role: self.runtime.decision_routes(role) for role in DISCUSSION_SEAT_ROLES}
        accounts = AccountBook.of(self.runtime.journal)
        now = self._utc()
        states = {}
        for seats in decisions.values():
            for seat in seats:
                state = decision_seat_state(accounts, seat.provider_id, seat.account_id, now)
                if state is not None:
                    states[seat.provider_id] = state
        chosen = select_ensemble_mode(
            mode,
            routing=policy.original_routing.to_routing(),
            policy=policy.original_ensemble_policy.to_policy(),
            forecast_routes=forecasts,
            decision_routes=decisions,
            seat_states=states,
        )
        if isinstance(chosen, EnsembleModeHold):
            return policy, (), chosen.reason
        return (
            replace(
                policy,
                original_configured_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(
                    chosen.configured_policy
                ),
                original_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(
                    chosen.effective_policy
                ),
                original_routing=RoutingSnapshotV1.from_routing(chosen.routing),
                original_single_scope=_single_scope(chosen),
            ),
            chosen.forecast_routes,
            None,
        )

    async def run_boundary(self, boundary_exch_ms: int) -> CycleRun:
        """Reserve the event-loop owner before the first I/O; overlapping work stays held."""
        if self._running:
            raise CycleRefusedError("CYCLE_OWNER_BUSY")
        self._running = True
        self._operation = asyncio.current_task()
        self._idle.clear()
        try:
            return await self._run_boundary(boundary_exch_ms)
        finally:
            self._operation = None
            self._running = False
            self._idle.set()

    async def _run_boundary(self, boundary_exch_ms: int) -> CycleRun:  # noqa: C901, PLR0912, PLR0915 -- One original boundary owns forecast, pool and its retained handoff.
        if self._closed:
            raise CycleRefusedError("CYCLE_OWNER_CLOSED")
        boundary = _exchange_ms(boundary_exch_ms)
        cycle_id = cycle_id_of(boundary)
        supplied = self._policy()
        if type(supplied) is not CyclePolicy:
            raise CycleRefusedError("NATIVE_CYCLE_POLICY_REQUIRED")
        policy = replace(supplied)
        existing = [e.record for e in self._entries()]
        recorded = any(
            isinstance(
                row,
                (
                    CycleStartedRecord,
                    CycleStartedRecordV2,
                    CycleStartedRecordV3,
                    CheckStatus,
                    CycleSkippedRecord,
                    CycleAbortedRecord,
                    CycleFinishedRecord,
                ),
            )
            and row.cycle_id == cycle_id
            for row in existing
        )
        if not policy.enabled:
            if not recorded and self._capture_baseline is not None:
                self._capture_baseline(boundary, policy)
            return CycleRun(cycle_id, "DISABLED", ())
        policy.require_forecast_v1()
        handoff = None if self._capture_handoff is None else self._capture_handoff(policy)
        if recorded:
            if any(
                isinstance(row, CycleFinishedRecord) and row.cycle_id == cycle_id
                for row in existing
            ):
                self._finish_pool(cycle_id)
                decisions, reason = await self._finish_handoff(cycle_id, handoff)
                return CycleRun(cycle_id, "ALREADY_RECORDED", (), decisions, reason)
            return CycleRun(cycle_id, "ALREADY_RECORDED", ())
        captured = (
            None if self._capture_baseline is None else self._capture_baseline(boundary, policy)
        )
        routes = self.runtime.forecast_routes()
        policy, routes, mode_hold = self._mode_at_boundary(policy, routes)
        if not routes or self._prepare is None:
            self._skip(
                cycle_id,
                boundary,
                None,
                ("NTC.AI_UNAVAILABLE", "CORE." + (mode_hold or "CONTEXT_OR_ROUTE_UNAVAILABLE")),
            )
            return CycleRun(cycle_id, "CAPABILITY_UNAVAILABLE", (), handoff_reason=mode_hold)
        original: OriginalDeadlineV1 | None
        original_window = None
        if self._original_timing:
            original, original_window = self._capture_timed_operation(boundary, policy)
            cut = original.origin.exchange_ms if captured is None else captured.as_of_exch_ms
            if cut is None:
                raise CycleRefusedError("ORIGINAL_EXCHANGE_TIMING_REQUIRED")
            now, deadline = cut, original.deadline_utc_ns
        else:
            now, deadline, original = self._boundary_deadline(boundary, policy, captured)
        build = self._build(now, policy.symbols) if captured is None else captured.build
        if type(build) is not PackBuild:
            raise CycleRefusedError("NATIVE_PERSISTED_PACK_OWNER_REQUIRED")
        for skip in build.skipped:
            self._skip(cycle_id, boundary, skip.symbol, ("PACK." + skip.code,))
        if build.pack is None:
            return CycleRun(cycle_id, "PACK_SKIPPED", ())
        pack = EvidencePack.model_validate(build.pack.model_dump(mode="python"), strict=True)
        if pack.as_of_exch_ms != now:
            raise CycleRefusedError("ORIGINAL_PACK_CUT_REQUIRED")
        start = self._start_record(
            cycle_id,
            boundary,
            pack,
            routes,
            policy,
            original,
            original_call_window=original_window,
        )
        self._open = (cycle_id, start.record_hash, pack.content_sha256(), routes)
        self._attempts = {
            request_id_of(cycle_id, Role.FORECASTER, r.provider_id, 0): (r, 0) for r in routes
        }
        tasks = [
            asyncio.create_task(self._one(route, cycle_id, pack, deadline)) for route in routes
        ]
        self._batch = tasks
        try:
            results = await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise
        finally:
            self._batch = []
        outcomes = tuple(
            sorted(
                (outcome for result in results for outcome in result[0]),
                key=lambda row: row.request_id,
            )
        )
        predictions = tuple(sorted(prediction for result in results for prediction in result[1]))
        complete = all(result[2] for result in results)
        self.runtime.journal.append(
            CycleFinishedRecord(
                at_utc_ns=self._utc(),
                cycle_id=cycle_id,
                started_record_hash=start.record_hash,
                pack_sha256=pack.content_sha256(),
                state=CycleFinishState.COMPLETE if complete else CycleFinishState.INCOMPLETE,
                requests=outcomes,
                prediction_ids=predictions,
            )
        )
        self._open = None
        self._attempts = {}
        self._finish_pool(cycle_id)
        decisions, reason = await self._finish_handoff(cycle_id, handoff)
        return CycleRun(
            cycle_id, "COMPLETE" if complete else "INCOMPLETE", predictions, decisions, reason
        )

    async def _finish_handoff(
        self, cycle_id: str, handoff: CycleHandoff | None
    ) -> CycleHandoffResult:
        if handoff is None:
            return (), None
        self._handoff_active = True
        try:
            result = await handoff(cycle_id)
            self.last_refusal = result[1]
            return result
        finally:
            self._handoff_active = False

    def _finish_pool(self, cycle_id: str) -> None:
        if self.pool is not None:
            self.pool.persist(cycle_id)

    def wake(self) -> None:
        """A Hub/configuration notification triggers a fresh owned-clock read, never authority."""
        self._wake.set()

    def _now_exchange(self) -> int:
        now = _exchange_ms(self._exchange())
        if self._last_exchange_ms is not None and now < self._last_exchange_ms:
            raise CycleRefusedError("EXCHANGE_CLOCK_REGRESSED")
        self._last_exchange_ms = now
        return now

    def _next_boundary(self, now: int, policy: CyclePolicy) -> tuple[int, int]:
        period = policy.cadence_s * _MS_PER_S
        boundary = now // period * period
        due = boundary + policy.cycle_offset_s * _MS_PER_S
        if due < now:
            boundary += period
            due = boundary + policy.cycle_offset_s * _MS_PER_S
        _exchange_ms(due)
        return due, boundary

    async def start(self) -> None:
        if self._task is not None or self._closed:
            raise CycleRefusedError("CYCLE_ALREADY_STARTED_OR_CLOSED")
        self.recover()
        self._task = asyncio.create_task(self._pump())

    def _current_policy(self) -> CyclePolicy:
        supplied = self._policy()
        if type(supplied) is not CyclePolicy:
            raise CycleRefusedError("NATIVE_CYCLE_POLICY_REQUIRED")
        return replace(supplied)

    def _refresh_offset(self, previous: CyclePolicy) -> None:
        current = self._current_policy()
        if (current.cycle_offset_s, current.cadence_s) != (
            previous.cycle_offset_s,
            previous.cadence_s,
        ):
            self._heap.clear()

    async def _pump(self) -> None:
        # One deadline heap and event wait, never a periodic sleep/poll loop.
        while not self._closed:
            self._wake.clear()
            policy = self._current_policy()
            try:
                now = self._now_exchange()
            except (ValueError, RuntimeError):
                self.last_refusal = "EXCHANGE_CLOCK_UNAVAILABLE"
                self._heap.clear()
                await self._wake.wait()
                continue
            if not self._heap:
                heapq.heappush(self._heap, self._next_boundary(now, policy))
            due, boundary = self._heap[0]
            if now >= due:
                heapq.heappop(self._heap)
                if now - due <= policy.forecast_deadline_s * _MS_PER_S:
                    try:
                        await self.run_boundary(boundary)
                    except CycleRefusedError as error:
                        self.last_refusal = error.code
                # Skip genuinely unobserved past boundaries, without inventing
                # historical clock/source facts or catching up paid calls.
                try:
                    following = self._next_boundary(self._now_exchange(), policy)
                except (ValueError, RuntimeError):
                    self.last_refusal = "EXCHANGE_CLOCK_UNAVAILABLE"
                    self._heap.clear()
                    await self._wake.wait()
                    continue
                if following[1] <= boundary:
                    period = policy.cadence_s * _MS_PER_S
                    following = (due + period, boundary + period)
                heapq.heappush(self._heap, following)
                continue
            try:
                async with asyncio.timeout((due - now) / _MS_PER_S):
                    await self._wake.wait()
            except TimeoutError:
                pass
            if self._heap and self._heap[0] == (due, boundary):
                self._refresh_offset(policy)

    async def close(self) -> None:
        if self._closing_task is None:
            self._closed = True
            self._wake.set()
            task, self._task = self._task, None
            if task is not None:
                task.cancel()
            self._closing_task = asyncio.create_task(self._close_owned(task))
        await BrainRuntime._join_cleanup(self._closing_task)  # noqa: SLF001 -- Same owned-cleanup join retains failure/cancellation until retirement.

    async def _close_owned(self, task: asyncio.Task[None] | None) -> None:
        failure: BaseException | None = None
        if task is not None:
            (retired,) = await asyncio.gather(task, return_exceptions=True)
            if isinstance(retired, BaseException) and not isinstance(
                retired, asyncio.CancelledError
            ):
                failure = retired
        try:
            await self._close_children()
        except BaseException as cleanup:
            if failure is not None:
                raise failure from cleanup
            raise
        if failure is not None:
            raise failure

    async def _close_children(self) -> None:
        operation = self._operation
        if (
            self._handoff_active
            and operation is not None
            and operation is not asyncio.current_task()
        ):
            if not operation.done():
                operation.cancel()
            (retired,) = await asyncio.gather(operation, return_exceptions=True)
            if isinstance(retired, BaseException) and not isinstance(
                retired, asyncio.CancelledError
            ):
                raise retired
        for child in self._batch:
            child.cancel()
        if self._batch:
            await asyncio.gather(*self._batch, return_exceptions=True)
        if self._requests:
            await asyncio.gather(
                *(self.runtime.cancel(request_id) for request_id in tuple(self._requests)),
                return_exceptions=True,
            )
            self._requests.clear()
        # Child cancellation above releases the reserved operation's finally.
        # Wait for that real lifetime, without holding a lock across I/O.
        await self._idle.wait()
        self._finish_shutdown()

    def _finish_shutdown(self) -> None:
        opened, self._open = self._open, None
        attempts, self._attempts = self._attempts, {}
        if opened is not None:
            cycle_id, started_hash, pack_hash, _routes = opened
            # The actual accepted journal, not a synthetic provider result,
            # determines which deliveries remain uncertain after cancellation.
            outcomes = tuple(
                sorted(
                    (
                        self._request_end(
                            route,
                            request_id,
                            attempt=attempt,
                            reason="CORE.SHUTDOWN",
                        )
                        for request_id, (route, attempt) in attempts.items()
                    ),
                    key=lambda row: row.request_id,
                )
            )
            predictions = tuple(
                sorted(
                    entry.record.prediction_id
                    for entry in self._entries()
                    if type(entry.record) is PredictionRecord and entry.record.cycle_id == cycle_id
                )
            )
            self.runtime.journal.append(
                CycleFinishedRecord(
                    at_utc_ns=self._utc(),
                    cycle_id=cycle_id,
                    started_record_hash=started_hash,
                    pack_sha256=pack_hash,
                    state=CycleFinishState.INCOMPLETE,
                    requests=outcomes,
                    prediction_ids=predictions,
                )
            )
