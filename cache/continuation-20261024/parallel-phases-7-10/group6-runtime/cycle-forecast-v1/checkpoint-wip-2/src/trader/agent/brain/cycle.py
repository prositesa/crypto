"""B8 Core forecast cycle policy and orchestration (source packet in progress).

Only the native composition owner supplies clock/pack/request contexts. Data
objects here grant no peer, charter, release, account or trading authority.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from trader.agent.brain.pack import PackBuild
from trader.agent.brain.routing import ForecastPreparer, ForecastRoute
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError
from trader_domain.brain_catalog import Role
from trader_domain.brain_context import GroundingContractError, PreparedGroundedContext
from trader_domain.brain_ids import MAX_INT64, cycle_id_of, request_id_of
from trader_domain.brain_outputs import Abstain, ForecastV1, Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AbortReason,
    AiCallRecord,
    AiDispatchRecord,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleSkippedRecord,
    CycleStartedRecord,
    ForecastCall,
    JournalEntry,
    PredictionRecord,
    read_entry,
)
from trader_domain.brain_wire import BrainCallRequest, CallPurpose
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from trader_domain.clock import Clock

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


class CycleRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise CycleRefusedError("CYCLE_POLICY_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class CyclePolicy:
    enabled: bool
    symbols: tuple[str, ...]
    cycle_offset_s: int
    forecast_deadline_s: int
    horizons_s: tuple[int, ...]

    def __post_init__(self) -> None:
        if (
            type(self.enabled) is not bool
            or type(self.symbols) is not tuple
            or not 1 <= len(self.symbols) <= _MAX_SYMBOLS
        ):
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


class BrainCycleEngine:
    """Actual forecast orchestration over the held Core runtime/journal/pack owner.

    Ports are trusted composition seams, not proof of native source or charter.
    A missing SI6 preparer refuses before any call. Runtime rechecks admission;
    this engine never fabricates an AI_CALL or provider ABSTAIN for a refusal.
    """

    def __init__(
        self,
        runtime: BrainRuntime,
        clock: Clock,
        *,
        build_pack: Callable[[int, tuple[str, ...]], PackBuild],
        exchange_ms: Callable[[], int],
        policy: Callable[[], CyclePolicy],
        prepare: ForecastPreparer | None,
    ) -> None:
        if type(runtime) is not BrainRuntime or not all(
            callable(p) for p in (build_pack, exchange_ms, policy)
        ):
            raise CycleRefusedError("CYCLE_OWNER_REQUIRED")
        self.runtime, self.clock = runtime, clock
        self._build, self._exchange, self._policy, self._prepare = (
            build_pack,
            exchange_ms,
            policy,
            prepare,
        )
        self._lock = asyncio.Lock()
        self._requests: set[str] = set()

    def _entries(self) -> tuple[JournalEntry, ...]:
        return tuple(read_entry(entry.line()) for entry in self.runtime.journal.replay())

    def _utc(self) -> int:
        return _integer(self.clock.now_utc_ns(), 0, MAX_INT64)

    def recover(self) -> None:
        """Close durably open cycles as CRASH, never replay their model calls."""
        starts = {}
        closed = set()
        for entry in self._entries():
            row = entry.record
            if type(row) is CycleStartedRecord:
                if row.cycle_id in starts:
                    raise CycleRefusedError("DUPLICATE_CYCLE_START")
                starts[row.cycle_id] = entry
            elif type(row) is CycleFinishedRecord:
                start = starts.get(row.cycle_id)
                if (
                    start is None
                    or row.cycle_id in closed
                    or row.started_record_hash != start.record_hash
                    or row.pack_sha256 != start.record.pack_sha256
                ):
                    raise CycleRefusedError("CYCLE_TERMINAL_BINDING_REFUSED")
                closed.add(row.cycle_id)
            elif type(row) is CycleAbortedRecord:
                if row.cycle_id not in starts or row.cycle_id in closed:
                    raise CycleRefusedError("CYCLE_ABORT_BINDING_REFUSED")
                closed.add(row.cycle_id)
        for cycle_id in sorted(set(starts) - closed):
            self.runtime.journal.append(
                CycleAbortedRecord(
                    at_utc_ns=self._utc(), cycle_id=cycle_id, reason=AbortReason.CRASH
                )
            )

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
        self, route: ForecastRoute, cycle_id: str, request_id: str, *, reason: str
    ) -> CycleRequestFinish:
        debit = None
        for entry in self._entries():
            row = entry.record
            if type(row) is AiCallRecord and row.request_id == request_id:
                return CycleRequestFinish(
                    provider_id=route.provider_id,
                    request_id=request_id,
                    attempt=0,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=entry.record_hash,
                    reason_code=reason,
                )
            if type(row) is AiDispatchRecord and row.request_id == request_id:
                debit = row
        return CycleRequestFinish(
            provider_id=route.provider_id,
            request_id=request_id,
            attempt=0,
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
            request_id_of(cycle_id, Role.FORECASTER, route.provider_id, 0),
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
        return request

    async def _one(
        self, route: ForecastRoute, cycle_id: str, pack: EvidencePack, deadline: int
    ) -> tuple[CycleRequestFinish, tuple[str, ...], bool]:
        request_id = request_id_of(cycle_id, Role.FORECASTER, route.provider_id, 0)
        try:
            if self._prepare is None:
                raise CycleRefusedError("CONTEXT_OWNER_UNAVAILABLE")
            context = self._prepare(route, cycle_id, pack, deadline, 0, None)
            request = self._original_request(context, route, cycle_id, pack, deadline)
            self._requests.add(request_id)
            future = self.runtime.submit(
                BrainJob(route.provider_id, request, None, None, 0, 0, pack, None)
            )
            remaining = deadline - self._utc()
            if remaining < 0:
                raise TimeoutError
            async with asyncio.timeout(remaining / NS_PER_S):
                receipt = await future
            entry = next(
                (entry for entry in self._entries() if entry.record_hash == receipt.journal_hash),
                None,
            )
            if (
                entry is None
                or type(entry.record) is not AiCallRecord
                or entry.record.request_id != request_id
            ):
                raise CycleRefusedError("ACTUAL_CALL_RECORD_REQUIRED")
            row = entry.record
            parsed = context.validate_result(row.result)
            predictions = []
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
                    _exchange_ms(self._exchange()),
                )
                for forecast in parsed.answer.forecasts:
                    native = PredictionRecord.of_row(forecast, call, at_utc_ns=self._utc())
                    self.runtime.journal.append(native)
                    predictions.append(native.prediction_id)
            finish = CycleRequestFinish(
                provider_id=route.provider_id,
                request_id=request_id,
                attempt=0,
                state=CycleRequestState.RESULT_RECORDED,
                result_record_hash=entry.record_hash,
                reason_code=None
                if type(parsed) is Parsed
                else parsed.reason.value
                if type(parsed) is Abstain
                else "CORE.NO_USABLE_FORECAST",
            )
            return finish, tuple(predictions), True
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
            finish = self._request_end(route, cycle_id, request_id, reason="CORE.FORECAST_REFUSED")
            return finish, (), finish.state is not CycleRequestState.DELIVERY_UNKNOWN

    async def run_boundary(self, boundary_exch_ms: int) -> CycleRun:
        """One actual boundary, serialized/deduped against the journal; no synthetic answer."""
        async with self._lock:
            boundary = _exchange_ms(boundary_exch_ms)
            cycle_id = cycle_id_of(boundary)
            supplied = self._policy()
            if type(supplied) is not CyclePolicy:
                raise CycleRefusedError("NATIVE_CYCLE_POLICY_REQUIRED")
            policy = replace(supplied)
            if not policy.enabled:
                return CycleRun(cycle_id, "DISABLED", ())
            policy.require_forecast_v1()
            existing = [e.record for e in self._entries()]
            if any(
                isinstance(
                    row,
                    (
                        CycleStartedRecord,
                        CycleSkippedRecord,
                        CycleAbortedRecord,
                        CycleFinishedRecord,
                    ),
                )
                and row.cycle_id == cycle_id
                for row in existing
            ):
                return CycleRun(cycle_id, "ALREADY_RECORDED", ())
            routes = self.runtime.forecast_routes()
            if not routes or self._prepare is None:
                self._skip(
                    cycle_id,
                    boundary,
                    None,
                    ("NTC.AI_UNAVAILABLE", "CORE.CONTEXT_OR_ROUTE_UNAVAILABLE"),
                )
                return CycleRun(cycle_id, "CAPABILITY_UNAVAILABLE", ())
            now = _exchange_ms(self._exchange())
            build = self._build(now, policy.symbols)
            if type(build) is not PackBuild:
                raise CycleRefusedError("NATIVE_PERSISTED_PACK_OWNER_REQUIRED")
            for skip in build.skipped:
                self._skip(cycle_id, boundary, skip.symbol, ("PACK." + skip.code,))
            if build.pack is None:
                return CycleRun(cycle_id, "PACK_SKIPPED", ())
            pack = EvidencePack.model_validate(build.pack.model_dump(mode="python"), strict=True)
            if pack.as_of_exch_ms != now:
                raise CycleRefusedError("ORIGINAL_PACK_CUT_REQUIRED")
            deadline = self._utc() + policy.forecast_deadline_s * NS_PER_S
            _integer(deadline, 0, MAX_INT64)
            start = self.runtime.journal.append(
                CycleStartedRecord(
                    at_utc_ns=self._utc(),
                    cycle_id=cycle_id,
                    boundary_exch_ms=boundary,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    symbols=tuple(sorted(row.symbol for row in pack.symbols)),
                    providers=tuple(route.provider_id for route in routes),
                )
            )
            results = await asyncio.gather(
                *(self._one(route, cycle_id, pack, deadline) for route in routes)
            )
            outcomes = tuple(
                sorted((result[0] for result in results), key=lambda row: row.request_id)
            )
            predictions = tuple(
                sorted(prediction for result in results for prediction in result[1])
            )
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
            return CycleRun(cycle_id, "COMPLETE" if complete else "INCOMPLETE", predictions)
