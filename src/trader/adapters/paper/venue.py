"""Keyless Paper ports: detached shared Core -> original FULL commit -> reply/events.

No DispatchToken, PAPER risk-root restoration or LIVE permission is issued here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from typing import TYPE_CHECKING

from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.state import (
    PaperOperationClock,
    apply_observation,
    capture_engine,
    restore_engine,
)
from trader.adapters.paper.wire import PaperWire, WirePlan
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import MarginType, PositionSide, WorkingType
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.outcomes import ClassifiedOutcome, ClassifiedWriteOutcome, OutcomeClass
from trader_domain.paper_ports import (
    PaperDelivery,
    PaperEngineRecord,
    PaperFillFacts,
    PaperIntentContext,
    PaperIntentSource,
    PaperOrderFacts,
    PaperSaved,
    PaperState,
    PaperStore,
    PaperTransition,
    decode_state,
    encode_state,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.user_events import (
    AccountBalanceUpdate,
    AccountEvent,
    AccountPositionUpdate,
    AlgoEvent,
    EventStamp,
    ListenKeyExpired,
    OrderEvent,
    UserEvent,
)
from trader_domain.venue_core import CoreAlgo, CoreFill, CoreOrder, VenueCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    AmendRequest,
    CancelRequest,
    ConfigKind,
    OrderRequest,
    OrderStatus,
    OrderStore,
    SettingRequest,
    VenueAlgo,
    VenueBalance,
    VenueCapabilities,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterable

    from pydantic import BaseModel

    from trader_domain.market_ports import Waiter
    from trader_domain.paper_ports import Operation, ReplyKind
    from trader_domain.risk_inputs import BracketTable
    from trader_domain.venue_profile import VenueProfile

_ZERO = Decimal(0)
_WORKING = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
type WriteRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


def _total(values: Iterable[Decimal]) -> Decimal:
    with localcontext(Context(prec=400)):
        return sum(values, _ZERO)


def _model_json(value: BaseModel) -> str:
    return canonical_json(
        plain_object(loads_strict(value.model_dump_json(warnings="error").encode("utf-8")))
    )


@dataclass(frozen=True, slots=True)
class _Commit:
    operation: Operation
    operation_id: str
    input_digest: str
    reply_kind: ReplyKind
    reply_json: str
    contexts: tuple[PaperIntentContext, ...]


class PaperVenue:
    """Original durable port instance for one explicitly configured PAPER scope."""

    def __init__(
        self,
        settings: PaperSettings,
        market: PaperMarket,
        wire: PaperWire,
        store: PaperStore,
        intents: PaperIntentSource,
        waiter: Waiter,
    ) -> None:
        if (
            type(settings) is not PaperSettings
            or type(market) is not PaperMarket
            or type(wire) is not PaperWire
        ):
            raise TypeError("native explicit Paper configuration and producers required")
        self.settings = PaperSettings.model_validate(settings, strict=True)
        self.market, self.wire, self.store, self.intents, self.waiter = (
            market,
            wire,
            store,
            intents,
            waiter,
        )
        self._lock = asyncio.Lock()
        self._saved = store.latest(self.scope)
        self._state: PaperState | None = None
        if self._saved is not None:
            self._install(self._saved)

    @property
    def scope(self) -> VenueScope:
        return self.settings.scope

    def capabilities(self, key: InstrumentKey) -> VenueCapabilities:
        return self._profile(key).capabilities

    def _profile(self, key: InstrumentKey) -> VenueProfile:
        if type(key) is not InstrumentKey:
            raise TypeError("native instrument key required")
        for row in self.settings.profiles:
            if row.key == key:
                return row
        raise KeyError("instrument not configured")

    def _clock(self) -> PaperOperationClock:
        return self.market.capture_clock()

    def _install(self, saved: PaperSaved) -> None:
        state = decode_state(encode_state(saved.transition.state))
        if state.scope != self.scope or {r.profile.key for r in state.engines} != {
            r.key for r in self.settings.profiles
        }:
            raise ValueError("restored configuration scope/instrument set changed")
        genesis = self.store.operation(self.scope, "GENESIS")
        expected = sha256(_model_json(self.settings).encode("ascii")).hexdigest()
        if genesis is None or genesis.transition.input_digest != expected:
            raise ValueError("original complete Paper configuration changed across restart")
        clock = self._clock()
        for record in state.engines:
            self._restore(record, clock)
        self._saved, self._state = saved, state

    def _restore(self, record: PaperEngineRecord, clock: PaperOperationClock) -> VenueCore:
        capital = next(row for row in self.settings.capital if row.key == record.profile.key)
        return restore_engine(
            record,
            clock,
            self._profile(record.profile.key),
            initial_wallet=capital.wallet,
            initial_collateral=capital.isolated_collateral,
            initial_leverage=capital.leverage,
        )

    def _cores(
        self, state: PaperState, clock: PaperOperationClock
    ) -> dict[InstrumentKey, VenueCore]:
        return {row.profile.key: self._restore(row, clock) for row in state.engines}

    async def _genesis(self, clock: PaperOperationClock) -> PaperState:
        current = self.store.latest(self.scope)
        if current is not None and (
            self._saved is None or current.revision != self._saved.revision
        ):
            self._install(current)
        if self._state is not None:
            return self._state
        capital = {row.key: row for row in self.settings.capital}
        engines = tuple(
            capture_engine(
                VenueCore(
                    profile,
                    clock,
                    wallet=capital[profile.key].wallet,
                    isolated_collateral=capital[profile.key].isolated_collateral,
                    leverage=capital[profile.key].leverage,
                ),
                book_update_id=None,
                mark_event_ms=None,
                captured_utc_ns=clock.now_utc_ns(),
            )
            for profile in self.settings.profiles
        )
        state = PaperState(
            format_version=1,
            fill_model_version=1,
            calibration="UNCALIBRATED",
            scope=self.scope,
            engines=engines,
            contexts=(),
            wire_counter=0,
        )
        transition = PaperTransition(
            format_version=1,
            scope=self.scope,
            operation_id="GENESIS",
            operation="GENESIS",
            input_digest=sha256(_model_json(self.settings).encode("ascii")).hexdigest(),
            expected_revision=0,
            utc_ns=clock.now_utc_ns(),
            state=state,
            orders=(),
            fills=(),
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )
        self._install(await self.store.commit(transition))
        return state

    def _plan(self, state: PaperState, clock: PaperOperationClock) -> WirePlan:
        return self.wire.plan(
            host=self.settings.rest_host,
            mono_ns=clock.monotonic_ns(),
            max_age_ns=self.settings.rtt_max_age_ns,
            seed=self.settings.seed,
            counter=state.wire_counter,
            rate=self.settings.fault_rate,
        )

    def _order(self, core: VenueCore, row: CoreOrder) -> VenueOrder:
        request = row.request
        generated = row.ownership is Ownership.EXCHANGE_LIQUIDATION
        return VenueOrder(
            scope=self.scope,
            key=request.key,
            family=core.profile.family,
            order_id=row.order_id,
            client_id=row.order_id if generated else request.client_id,
            side=request.side,
            order_type=AlgoType(request.order_type.value),
            status=row.status,
            quantity=request.quantity,
            executed_quantity=row.executed_quantity,
            price=request.price,
            average_price=row.average_price(inverse=core.inverse),
            tif=request.tif,
            good_till_date_ms=request.good_till_date_ms,
            reduce_only=request.reduce_only,
            update_time_ms=row.updated_ns // 1_000_000,
            ownership=row.ownership,
        )

    def _algo(self, core: VenueCore, row: CoreAlgo) -> VenueAlgo:
        request = row.request
        return VenueAlgo(
            scope=self.scope,
            key=request.key,
            family=core.profile.family,
            algo_id=row.algo_id,
            client_id=request.client_id,
            child_order_id=row.child_order_id,
            side=request.side,
            algo_type=request.algo_type,
            status=row.status,
            quantity=request.quantity,
            trigger_price=request.trigger_price,
            limit_price=request.limit_price,
            tif=request.tif,
            good_till_date_ms=request.good_till_date_ms,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=request.reduce_only,
            close_position=request.close_position,
            update_time_ms=row.updated_ns // 1_000_000,
            ownership=Ownership.OWN,
        )

    def _fill(self, core: VenueCore, row: CoreFill, index: int) -> VenueFill:
        order = core.orders[row.order_id]
        return VenueFill(
            scope=self.scope,
            key=core.profile.key,
            trade_id=f"PAPERF-{core.profile.key.text}-{index}",
            order_id=row.order_id,
            client_id=row.order_id if row.liquidation else order.request.client_id,
            side=order.request.side,
            quantity=row.quantity,
            price=row.price,
            commission=row.commission,
            commission_asset=core.profile.commission_asset,
            realized_pnl=row.realized_pnl,
            event_time_ms=row.utc_ns // 1_000_000,
            ownership=Ownership.EXCHANGE_LIQUIDATION if row.liquidation else Ownership.OWN,
        )

    def _stamp(self, clock: PaperOperationClock, native_ns: int) -> EventStamp:
        return EventStamp(
            scope=self.scope,
            received_mono_ns=clock.monotonic_ns(),
            received_utc_ns=clock.now_utc_ns(),
            event_time_ms=native_ns // 1_000_000,
            transaction_time_ms=native_ns // 1_000_000,
        )

    def _order_event(
        self,
        core: VenueCore,
        row: CoreOrder,
        clock: PaperOperationClock,
        fill: CoreFill | None,
        index: int | None,
    ) -> OrderEvent:
        request, order = row.request, self._order(core, row)
        return OrderEvent(
            kind="ORDER_TRADE_UPDATE",
            key=request.key,
            stamp=self._stamp(clock, row.updated_ns),
            order_id=row.order_id,
            client_id=order.client_id,
            execution_type="TRADE" if fill is not None else row.status.value,
            status=row.status,
            exchange_status=row.status.value,
            original_quantity=request.quantity,
            last_quantity=None if fill is None else fill.quantity,
            cumulative_quantity=row.executed_quantity,
            last_price=None if fill is None else fill.price,
            order_price=request.price,
            average_price=order.average_price,
            trade_id=None if index is None else f"PAPERF-{request.key.text}-{index}",
            modification_id=None,
            order_trade_time_ms=row.updated_ns // 1_000_000,
            side=request.side,
            order_type=order.order_type,
            tif=request.tif,
            position_side=PositionSide.BOTH,
            reduce_only=request.reduce_only,
            close_position=None,
            maker=None if fill is None else fill.maker,
            working_type=None,
            stop_price=None,
            activation_price=None,
            callback_rate=None,
            price_protect=None,
            commission=None if fill is None else fill.commission,
            commission_asset=None if fill is None else core.profile.commission_asset,
            margin_asset=core.profile.margin_asset,
            realized_pnl=None if fill is None else fill.realized_pnl,
            stp_raw=request.stp.value,
            price_match_raw=None,
            good_till_date_ms=request.good_till_date_ms,
            expiry_reason_raw=row.expiry_reason,
        )

    def _algo_event(self, _core: VenueCore, row: CoreAlgo, clock: PaperOperationClock) -> AlgoEvent:
        request = row.request
        return AlgoEvent(
            kind="ALGO_UPDATE",
            key=request.key,
            stamp=self._stamp(clock, row.updated_ns),
            algo_id=row.algo_id,
            client_algo_id=request.client_id,
            status=row.status,
            exchange_status=row.status.value,
            rejection_reason_raw=None,
            algo_type_raw=request.algo_type.value,
            order_type=request.algo_type,
            side=request.side,
            position_side=PositionSide.BOTH,
            tif=request.tif,
            quantity=request.quantity,
            child_order_id=row.child_order_id,
            actual_average_price=None,
            actual_quantity=None,
            actual_order_type_raw=None,
            trigger_price=request.trigger_price,
            order_price=request.limit_price,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=request.reduce_only,
            close_position=request.close_position,
            price_protect=request.price_protect,
            activated=row.activated,
            trigger_time_ms=None if row.child_order_id is None else row.updated_ns // 1_000_000,
            good_till_date_ms=request.good_till_date_ms,
            stp_raw=request.stp.value,
            price_match_raw=None,
        )

    def _account_event(
        self,
        core: VenueCore,
        cores: dict[InstrumentKey, VenueCore],
        clock: PaperOperationClock,
        change: Decimal,
        *,
        funding: bool,
    ) -> AccountEvent:
        return AccountEvent(
            kind="ACCOUNT_UPDATE",
            stamp=self._stamp(clock, clock.now_utc_ns()),
            reason_raw="FUNDING_FEE" if funding else "ORDER",
            balances=(
                AccountBalanceUpdate(
                    asset=core.profile.margin_asset,
                    wallet_balance=_total(
                        c.wallet
                        for c in cores.values()
                        if c.profile.margin_asset == core.profile.margin_asset
                    ),
                    cross_wallet_balance=None,
                    balance_change=change,
                ),
            ),
            positions=(
                AccountPositionUpdate(
                    key=core.profile.key,
                    position_side=PositionSide.BOTH,
                    signed_quantity=core.quantity,
                    entry_price=core.entry_price,
                    break_even_price=None,
                    cumulative_realized=None,
                    unrealized_pnl=None
                    if core.frame is None
                    else core.unrealized(core.frame.mark_price),
                    margin_type=MarginType.ISOLATED,
                    isolated_wallet=core.collateral,
                ),
            ),
            funding_symbol=core.profile.key.symbol if funding else None,
        )

    def _events(
        self, before: PaperState, cores: dict[InstrumentKey, VenueCore], clock: PaperOperationClock
    ) -> tuple[UserEvent, ...]:
        result: list[UserEvent] = []
        old = {record.profile.key: record for record in before.engines}
        for key, core in cores.items():
            prior = old[key]
            prior_orders = {r.order_id: r for r in prior.orders}
            for row in core.orders.values():
                previous = prior_orders.get(row.order_id)
                if row == previous:
                    continue
                seen = 0 if previous is None else len(previous.fills)
                if previous is None and row.status is not OrderStatus.REJECTED:
                    result.append(
                        self._order_event(
                            core, replace(row, fills=(), status=OrderStatus.NEW), clock, None, None
                        )
                    )
                for count, fill in enumerate(row.fills[seen:], start=seen + 1):
                    index = core.fills.index(fill) + 1
                    partial = replace(
                        row,
                        fills=row.fills[:count],
                        updated_ns=fill.utc_ns,
                        status=OrderStatus.FILLED
                        if count == len(row.fills) and row.executed_quantity == row.request.quantity
                        else OrderStatus.PARTIALLY_FILLED,
                    )
                    result.append(self._order_event(core, partial, clock, fill, index))
                if (previous is not None and seen == len(row.fills)) or row.status in {
                    OrderStatus.CANCELED,
                    OrderStatus.REJECTED,
                    OrderStatus.EXPIRED,
                }:
                    result.append(self._order_event(core, row, clock, None, None))
            prior_algos = {r.algo_id: r for r in prior.algos}
            result.extend(
                self._algo_event(core, row, clock)
                for row in core.algos.values()
                if prior_algos.get(row.algo_id) != row
            )
            new_fills = core.fills[len(prior.fills) :]
            new_income = core.income[len(prior.income) :]
            if new_fills or new_income:
                change = _total(
                    [
                        *(f.realized_pnl - f.commission for f in new_fills),
                        *(r.amount for r in new_income),
                    ]
                )
                result.append(
                    self._account_event(core, cores, clock, change, funding=bool(new_income))
                )
        return tuple(result)

    def _facts(
        self, state: PaperState, cores: dict[InstrumentKey, VenueCore]
    ) -> tuple[tuple[PaperOrderFacts, ...], tuple[PaperFillFacts, ...]]:
        contexts = {context.dispatch_key: context for context in state.contexts}
        orders: list[PaperOrderFacts] = []
        fills: list[PaperFillFacts] = []
        for core in cores.values():
            children = {
                algo.child_order_id: algo
                for algo in core.algos.values()
                if algo.child_order_id is not None
            }
            for row in core.orders.values():
                normal = self._order(core, row)
                context = contexts[row.request.dispatch_key]
                if row.ownership is Ownership.EXCHANGE_LIQUIDATION:
                    context = PaperIntentContext(
                        **{**context.model_dump(mode="python"), "origin": "SYSTEM"}
                    )
                child = children.get(row.order_id)
                orders.append(
                    PaperOrderFacts(
                        normal=normal,
                        conditional=None if child is None else self._algo(core, child),
                        context=context,
                        utc_ns=row.updated_ns,
                    )
                )
            orders.extend(
                PaperOrderFacts(
                    normal=None,
                    conditional=self._algo(core, algo),
                    context=contexts[algo.request.dispatch_key],
                    utc_ns=algo.updated_ns,
                )
                for algo in core.algos.values()
                if algo.child_order_id is None
            )
            fills.extend(
                PaperFillFacts(fill=self._fill(core, row, index), utc_ns=row.utc_ns)
                for index, row in enumerate(core.fills, start=1)
            )
        return tuple(orders), tuple(fills)

    async def _persist(
        self,
        before: PaperState,
        cores: dict[InstrumentKey, VenueCore],
        records: dict[InstrumentKey, PaperEngineRecord],
        clock: PaperOperationClock,
        plan: WirePlan,
        commit: _Commit,
    ) -> PaperSaved:
        state = PaperState(
            format_version=1,
            fill_model_version=1,
            calibration="UNCALIBRATED",
            scope=self.scope,
            engines=tuple(
                capture_engine(
                    core,
                    book_update_id=records[key].book_update_id,
                    mark_event_ms=records[key].mark_event_ms,
                    contract_event_ms=records[key].contract_event_ms,
                    captured_utc_ns=clock.now_utc_ns(),
                )
                for key, core in cores.items()
            ),
            contexts=commit.contexts,
            wire_counter=before.wire_counter + 1,
        )
        state = decode_state(encode_state(state))
        orders, fills = self._facts(state, cores)
        events = self._events(before, cores, clock)
        if plan.fault == "EVENT_DROP":
            events = ()
        if plan.fault == "EVENT_DUPLICATE":
            events = tuple(event for item in events for event in (item, item))
        if plan.fault == "EVENT_EXPIRE":
            events = (
                ListenKeyExpired(
                    kind="listenKeyExpired", stamp=self._stamp(clock, clock.now_utc_ns())
                ),
            )
        delivery = tuple(
            PaperDelivery(due_utc_ns=clock.now_utc_ns() + plan.event_delay_ns, event=event)
            for event in events
        )
        saved = await self.store.commit(
            PaperTransition(
                format_version=1,
                scope=self.scope,
                operation_id=commit.operation_id,
                operation=commit.operation,
                input_digest=commit.input_digest,
                expected_revision=0 if self._saved is None else self._saved.revision,
                utc_ns=clock.now_utc_ns(),
                state=state,
                orders=orders,
                fills=fills,
                events=delivery,
                wire_fault=plan.fault,
                reply_kind=commit.reply_kind,
                reply_json=commit.reply_json,
            )
        )
        self._install(saved)
        return saved

    def _prepare(
        self, before: PaperState, clock: PaperOperationClock, plan: WirePlan
    ) -> tuple[dict[InstrumentKey, VenueCore], dict[InstrumentKey, PaperEngineRecord]]:
        cores = self._cores(before, clock)
        records = {row.profile.key: row for row in before.engines}
        for key, core in cores.items():
            values = core.profile.model_dump(mode="python", warnings="error")
            values["latency_ns"] = plan.rtt_ns
            core.profile = type(core.profile).model_validate(values, strict=True)
            observation = self.market.observation(
                core.profile, records[key], clock, max_age_ns=self.settings.market_max_age_ns
            )
            apply_observation(core, observation.frame, new_book=observation.new_book)
            records[key] = capture_engine(
                core,
                book_update_id=observation.book_update_id,
                mark_event_ms=observation.mark_event_ms,
                contract_event_ms=observation.contract_event_ms,
                captured_utc_ns=clock.now_utc_ns(),
            )
        return cores, records

    async def refresh(self) -> PaperSaved:
        async with self._lock:
            clock = self._clock()
            before = await self._genesis(clock)
            plan = self._plan(before, clock)
            cores, records = self._prepare(before, clock, plan)
            revision = 0 if self._saved is None else self._saved.revision
            identity = f"MARKET:{revision}:{clock.now_utc_ns()}"
            digest = sha256(encode_state(before)).hexdigest()
            return await self._persist(
                before,
                cores,
                records,
                clock,
                plan,
                commit=_Commit(
                    operation="MARKET",
                    operation_id=identity,
                    input_digest=digest,
                    reply_kind="NONE",
                    reply_json="null",
                    contexts=before.contexts,
                ),
            )

    def _outcome[T](
        self, kind: OutcomeClass, rule: str, snapshot: T | None = None, *, code: int | None = None
    ) -> VenueResult[T]:
        return VenueResult(
            ClassifiedWriteOutcome(
                kind,
                "paper:" + rule,
                exchange_code=code,
                segment=self.scope.segment,
                reason_code=RiskCode.REJECTED_OTHER if kind is OutcomeClass.REJECTED else None,
            ),
            snapshot,
        )

    def _dispatch_id(self, operation: str, key: DispatchKey) -> str:
        return sha256(
            canonical_json(
                (operation, key.intent_id, key.purpose.value, key.attempt, key.slice)
            ).encode("ascii")
        ).hexdigest()

    def _stored_reply(
        self, saved: PaperSaved
    ) -> VenueOrder | VenueAlgo | VenueConfig | VenueIncome | None:
        raw = saved.transition.reply_json
        kind = saved.transition.reply_kind
        if kind == "ORDER":
            return VenueOrder.model_validate_json(raw, strict=True)
        if kind == "ALGO":
            return VenueAlgo.model_validate_json(raw, strict=True)
        if kind == "CONFIG":
            return VenueConfig.model_validate_json(raw, strict=True)
        if kind == "INCOME":
            return VenueIncome.model_validate_json(raw, strict=True)
        return None

    def _duplicate[T: (VenueOrder, VenueAlgo, VenueConfig)](
        self, saved: PaperSaved, reply_type: type[T]
    ) -> VenueResult[T]:
        if saved.transition.wire_fault == "BEFORE_NOT_SENT":
            return self._outcome(OutcomeClass.NOT_SENT, "original_not_sent")
        snapshot = reply_type.model_validate_json(saved.transition.reply_json, strict=True)
        code=self._matching_refusal(saved,snapshot)
        if code is not None:
            return self._outcome(OutcomeClass.REJECTED, "original_matching_refusal", code=code)
        return self._outcome(OutcomeClass.ACCEPTED, "original_committed_result", snapshot)

    @staticmethod
    def _matching_refusal(saved: PaperSaved, value: object) -> int | None:
        if not isinstance(value,VenueOrder) or value.status is not OrderStatus.REJECTED:
            return None
        matches=[row for engine in saved.transition.state.engines if engine.profile.key==value.key
                 for row in engine.orders if row.order_id==value.order_id]
        if len(matches)!=1 or type(matches[0].rejection_code) is not int:
            raise ValueError("committed native refusal has no exact Core reason")
        return matches[0].rejection_code

    @staticmethod
    def _reply_kind(reply_type: type[VenueOrder | VenueAlgo | VenueConfig]) -> ReplyKind:
        if reply_type is VenueOrder:
            return "ORDER"
        if reply_type is VenueAlgo:
            return "ALGO"
        return "CONFIG"

    def _context(self, before: PaperState, request: WriteRequest) -> tuple[PaperIntentContext, ...]:
        context = self.intents.context(request.dispatch_key)
        if type(context) is not PaperIntentContext or context.dispatch_key != request.dispatch_key:
            raise ValueError("actual original caller provenance required")
        existing = next(
            (row for row in before.contexts if row.dispatch_key == context.dispatch_key), None
        )
        if existing is not None and existing != context:
            raise ValueError("original provenance changed")
        return before.contexts if existing is not None else (*before.contexts, context)

    async def _write[T: (VenueOrder, VenueAlgo, VenueConfig)](
        self,
        operation: Operation,
        token: DispatchToken,
        request: WriteRequest,
        deadline_ns: int,
        action: Callable[[VenueCore], T],
        reply_type: type[T],
    ) -> VenueResult[T]:
        if (
            type(token) is not DispatchToken
            or token.key != request.dispatch_key
            or request.scope != self.scope
        ):
            raise ValueError("native matching dispatch capability and PAPER scope required")
        if (
            isinstance(request, (OrderRequest, AlgoRequest, AmendRequest))
            and request.envelope is not None
        ):
            raise ValueError("Paper cannot accept a LIVE envelope")
        request = type(request).model_validate(request, strict=True)
        self._profile(request.key)
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("native monotonic deadline required")
        async with self._lock:
            clock = self._clock()
            if clock.monotonic_ns() >= deadline_ns:
                return self._outcome(OutcomeClass.NOT_SENT, "deadline")
            identity = self._dispatch_id(operation, request.dispatch_key)
            digest = sha256(_model_json(request).encode("ascii")).hexdigest()
            prior = self.store.operation(self.scope, identity)
            if prior is not None:
                if prior.transition.input_digest != digest:
                    return self._outcome(OutcomeClass.STATE_CONFLICT, "dispatch_input_changed")
                return self._duplicate(prior, reply_type)
            before = await self._genesis(clock)
            plan = self._plan(before, clock)
            if plan.fault == "BEFORE_NOT_SENT":
                cores = self._cores(before, clock)
                records = {r.profile.key: r for r in before.engines}
                await self._persist(
                    before,
                    cores,
                    records,
                    clock,
                    plan,
                    commit=_Commit(
                        operation=operation,
                        operation_id=identity,
                        input_digest=digest,
                        reply_kind="NONE",
                        reply_json="null",
                        contexts=before.contexts,
                    ),
                )
                return self._outcome(OutcomeClass.NOT_SENT, "injected_before_send")
            try:
                cores, records = self._prepare(before, clock, plan)
                contexts = self._context(before, request)
                snapshot = action(cores[request.key])
                reply = _model_json(snapshot)
            except (ValueError, KeyError):
                return self._outcome(
                    OutcomeClass.REJECTED, "invalid_request_or_market_state", code=-2010
                )
            saved = await self._persist(
                before,
                cores,
                records,
                clock,
                plan,
                commit=_Commit(
                    operation=operation,
                    operation_id=identity,
                    input_digest=digest,
                    reply_kind=self._reply_kind(reply_type),
                    reply_json=reply,
                    contexts=contexts,
                ),
            )
            return await self._response(saved, snapshot, reply_type, plan, clock, deadline_ns)

    async def _response[T: (VenueOrder, VenueAlgo, VenueConfig)](
        self,
        saved: PaperSaved,
        snapshot: T,
        reply_type: type[T],
        plan: WirePlan,
        clock: PaperOperationClock,
        deadline_ns: int,
    ) -> VenueResult[T]:
        await self.waiter.wait_until(clock.monotonic_ns() + plan.rtt_ns)
        if plan.fault == "AFTER_LOST_REPLY" or self.market.clock.monotonic_ns() >= deadline_ns:
            return self._outcome(OutcomeClass.INDETERMINATE, "committed_reply_lost")
        code=self._matching_refusal(saved,snapshot)
        if code is not None:
            return self._outcome(OutcomeClass.REJECTED, "matching_refusal", code=code)
        return self._outcome(
            OutcomeClass.ACCEPTED,
            "durable_reply",
            reply_type.model_validate_json(saved.transition.reply_json, strict=True),
        )

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self._write(
            "SUBMIT_ORDER",
            token,
            request,
            deadline_ns,
            lambda core: self._order(core, core.accept(request)),
            VenueOrder,
        )

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return await self._write(
            "SUBMIT_ALGO",
            token,
            request,
            deadline_ns,
            lambda core: self._algo(core, core.conditional(request)),
            VenueAlgo,
        )

    def _target(self, core: VenueCore, request: CancelRequest | AmendRequest, *, algo: bool) -> str:
        records = core.algos if algo else core.orders
        for identity, row in records.items():
            if identity == request.venue_order_id or row.request.client_id == request.client_id:
                return identity
        raise KeyError("unknown native target")

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        if request.store is not OrderStore.ORDER:
            raise ValueError("normal store required")
        return await self._write(
            "CANCEL_ORDER",
            token,
            request,
            deadline_ns,
            lambda core: self._order(core, core.cancel(self._target(core, request, algo=False))),
            VenueOrder,
        )

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        if request.store is not OrderStore.ALGO:
            raise ValueError("conditional store required")
        return await self._write(
            "CANCEL_ALGO",
            token,
            request,
            deadline_ns,
            lambda core: self._algo(
                core, core.cancel_conditional(self._target(core, request, algo=True))
            ),
            VenueAlgo,
        )

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self._write(
            "AMEND_ORDER",
            token,
            request,
            deadline_ns,
            lambda core: self._order(
                core,
                core.revise(
                    self._target(core, request, algo=False),
                    quantity=request.quantity,
                    price=request.price,
                ),
            ),
            VenueOrder,
        )

    def _setting(self, core: VenueCore, request: SettingRequest, *, leverage: bool) -> VenueConfig:
        if leverage:
            if (
                request.leverage is None
                or request.margin_type is not None
                or core.quantity
                or any(row.status in _WORKING for row in core.orders.values())
            ):
                raise ValueError("leverage changes require a flat unencumbered explicit target")
            if request.leverage > core.profile.brackets.tiers[0].max_leverage:
                raise ValueError("leverage exceeds configured bracket")
            core.leverage = request.leverage
        elif request.margin_type is not MarginType.ISOLATED or request.leverage is not None:
            raise ValueError("only explicit implemented isolated model accepted")
        return self._config(ConfigKind.SYMBOL_CONFIG, core)

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self._write(
            "LEVERAGE",
            token,
            request,
            deadline_ns,
            lambda core: self._setting(core, request, leverage=True),
            VenueConfig,
        )

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self._write(
            "MARGIN_TYPE",
            token,
            request,
            deadline_ns,
            lambda core: self._setting(core, request, leverage=False),
            VenueConfig,
        )

    def _config(self, kind: ConfigKind, core: VenueCore | None) -> VenueConfig:
        return VenueConfig(
            scope=self.scope,
            kind=kind,
            key=None if core is None else core.profile.key,
            leverage=core.leverage
            if core is not None and kind is ConfigKind.SYMBOL_CONFIG
            else None,
            margin_type=MarginType.ISOLATED if kind is ConfigKind.SYMBOL_CONFIG else None,
            dual_side_position=False
            if kind in {ConfigKind.ACCOUNT_CONFIG, ConfigKind.POSITION_MODE}
            else None,
            multi_assets_margin=False
            if kind in {ConfigKind.ACCOUNT_CONFIG, ConfigKind.ASSET_MODE}
            else None,
            trading_status=None,
            brackets=core.profile.brackets
            if core is not None and kind is ConfigKind.BRACKETS
            else None,
            maker_commission=core.profile.maker_fee
            if core is not None and kind is ConfigKind.COMMISSION
            else None,
            taker_commission=core.profile.taker_fee
            if core is not None and kind is ConfigKind.COMMISSION
            else None,
        )

    def _keys(
        self, cores: dict[InstrumentKey, VenueCore], key: InstrumentKey | None
    ) -> tuple[InstrumentKey, ...]:
        if key is not None:
            self._profile(key)
        return tuple(cores) if key is None else (key,)

    async def _read[T](
        self, deadline_ns: int, fetch: Callable[[dict[InstrumentKey, VenueCore]], T]
    ) -> VenueResult[T]:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("native monotonic deadline required")
        async with self._lock:
            clock = self._clock()
            if clock.monotonic_ns() >= deadline_ns:
                return VenueResult(ClassifiedOutcome(OutcomeClass.NOT_SENT, "paper:deadline"), None)
            state = await self._genesis(clock)
            try:
                snapshot = fetch(self._cores(state, clock))
            except KeyError:
                return VenueResult(
                    ClassifiedOutcome(
                        OutcomeClass.STATE_CONFLICT, "paper:not_found", exchange_code=-2013
                    ),
                    None,
                )
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read"), snapshot
            )

    def _find_order(self, core: VenueCore, client_id: str) -> VenueOrder:
        for row in core.orders.values():
            value = self._order(core, row)
            if value.client_id == client_id:
                return value
        raise KeyError("normal client id not recorded")

    def _find_algo(self, core: VenueCore, client_id: str) -> VenueAlgo:
        for row in core.algos.values():
            if row.request.client_id == client_id:
                return self._algo(core, row)
        raise KeyError("conditional client id not recorded")

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self._read(deadline_ns, lambda cores: self._find_order(cores[key], client_id))

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return await self._read(deadline_ns, lambda cores: self._find_algo(cores[key], client_id))

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._order(cores[k], r)
                for k in self._keys(cores, key)
                for r in cores[k].orders.values()
                if r.status in _WORKING
            ),
        )

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._algo(cores[k], r)
                for k in self._keys(cores, key)
                for r in cores[k].algos.values()
                if r.status is AlgoStatus.NEW
            ),
        )

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        def fetch(cores: dict[InstrumentKey, VenueCore]) -> tuple[VenuePosition, ...]:
            return tuple(
                VenuePosition(
                    scope=self.scope,
                    key=k,
                    family=c.profile.family,
                    signed_quantity=c.quantity,
                    qty_unit=c.profile.qty_unit,
                    entry_price=c.entry_price,
                    mark_price=None if c.frame is None else c.frame.mark_price,
                    liquidation_price=c.liquidation_price(),
                    leverage=c.leverage,
                    margin_type=MarginType.ISOLATED,
                    margin_asset=c.profile.margin_asset,
                    unrealized_pnl=None if c.frame is None else c.unrealized(c.frame.mark_price),
                    update_time_ms=None if c.frame is None else c.frame.utc_ns // 1_000_000,
                )
                for k in self._keys(cores, key)
                for c in (cores[k],)
            )

        return await self._read(deadline_ns, fetch)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        def fetch(cores: dict[InstrumentKey, VenueCore]) -> tuple[VenueBalance, ...]:
            assets = sorted({c.profile.margin_asset for c in cores.values()})
            return tuple(
                VenueBalance(
                    scope=self.scope,
                    asset=asset,
                    wallet_balance=_total(
                        c.wallet for c in cores.values() if c.profile.margin_asset == asset
                    ),
                    available_balance=None,
                    unrealized_pnl=None
                    if any(
                        c.frame is None for c in cores.values() if c.profile.margin_asset == asset
                    )
                    else _total(
                        c.unrealized(c.frame.mark_price)
                        for c in cores.values()
                        if c.profile.margin_asset == asset and c.frame is not None
                    ),
                    update_time_ms=None
                    if self._saved is None
                    else self._saved.transition.utc_ns // 1_000_000,
                )
                for asset in assets
            )

        return await self._read(deadline_ns, fetch)

    @staticmethod
    def _window(since: int, until: int | None) -> None:
        if (
            type(since) is not int
            or since < 0
            or (until is not None and (type(until) is not int or until < since))
        ):
            raise ValueError("native ordered inclusive history window required")

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        self._window(since_ms, until_ms)
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._fill(cores[key], r, i)
                for i, r in enumerate(cores[key].fills, start=1)
                if since_ms <= r.utc_ns // 1_000_000
                and (until_ms is None or r.utc_ns // 1_000_000 <= until_ms)
            ),
        )

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        self._window(since_ms, until_ms)
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._order(cores[key], r)
                for r in cores[key].orders.values()
                if since_ms <= r.updated_ns // 1_000_000
                and (until_ms is None or r.updated_ns // 1_000_000 <= until_ms)
            ),
        )

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        self._window(since_ms, until_ms)
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._algo(cores[key], r)
                for r in cores[key].algos.values()
                if since_ms <= r.updated_ns // 1_000_000
                and (until_ms is None or r.updated_ns // 1_000_000 <= until_ms)
            ),
        )

    async def liquidations_since(
        self, key: InstrumentKey | None, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        self._window(since_ms, until_ms)
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                self._fill(cores[k], r, i)
                for k in self._keys(cores, key)
                for i, r in enumerate(cores[k].fills, start=1)
                if r.liquidation
                and since_ms <= r.utc_ns // 1_000_000
                and (until_ms is None or r.utc_ns // 1_000_000 <= until_ms)
            ),
        )

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        self._window(start_ms, end_ms)
        return await self._read(
            deadline_ns,
            lambda cores: tuple(
                VenueIncome(
                    scope=self.scope,
                    key=k,
                    transaction_id=r.transaction_id,
                    income_type=r.income_type,
                    asset=c.profile.margin_asset,
                    amount=r.amount,
                    event_time_ms=r.utc_ns // 1_000_000,
                )
                for k, c in cores.items()
                for r in c.income
                if start_ms <= r.utc_ns // 1_000_000 <= end_ms
            ),
        )

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns, lambda cores: self._config(ConfigKind.SYMBOL_CONFIG, cores[key])
        )

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns, lambda _cores: self._config(ConfigKind.ACCOUNT_CONFIG, None)
        )

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns, lambda _cores: self._config(ConfigKind.POSITION_MODE, None)
        )

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns, lambda _cores: self._config(ConfigKind.ASSET_MODE, None)
        )

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns,
            lambda cores: self._config(
                ConfigKind.TRADING_STATUS, None if key is None else cores[key]
            ),
        )

    async def brackets(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[BracketTable]:
        return await self._read(deadline_ns, lambda cores: cores[key].profile.brackets)

    async def commission(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return await self._read(
            deadline_ns, lambda cores: self._config(ConfigKind.COMMISSION, cores[key])
        )

    async def funding(
        self, key: InstrumentKey, transaction_id: str, rate: Decimal, *, utc_ns: int
    ) -> VenueIncome:
        """Only actual injected funding print; never estimate the next funding rate."""
        async with self._lock:
            clock = self._clock()
            before = await self._genesis(clock)
            identity = f"FUNDING:{key.text}:{transaction_id}"
            digest = sha256(
                canonical_json((key.text, transaction_id, rate, utc_ns)).encode("ascii")
            ).hexdigest()
            duplicate = self.store.operation(self.scope, identity)
            if duplicate is not None:
                if duplicate.transition.input_digest != digest:
                    raise ValueError("funding identity changed its original input")
                reply = self._stored_reply(duplicate)
                if not isinstance(reply, VenueIncome):
                    raise ValueError("stored funding reply kind changed")
                return reply
            plan = self._plan(before, clock)
            cores, records = self._prepare(before, clock, plan)
            core = cores[key]
            row = core.funding(transaction_id, rate, utc_ns=utc_ns)
            reply = VenueIncome(
                scope=self.scope,
                key=key,
                transaction_id=transaction_id,
                income_type=row.income_type,
                asset=core.profile.margin_asset,
                amount=row.amount,
                event_time_ms=utc_ns // 1_000_000,
            )
            await self._persist(
                before,
                cores,
                records,
                clock,
                plan,
                commit=_Commit(
                    operation="FUNDING",
                    operation_id=identity,
                    input_digest=digest,
                    reply_kind="INCOME",
                    reply_json=_model_json(reply),
                    contexts=before.contexts,
                ),
            )
            return reply

    async def events(self) -> AsyncIterator[UserEvent]:
        """At-least-once: actual committed batches, cursor ACK after their last yield."""
        previous = self.store.cursor(self.scope)
        sequence, revision = (0, None) if previous is None else previous
        for saved in self.store.batches(self.scope, after=sequence, limit=256):
            for delivery in saved.transition.events:
                clock = self._clock()
                if clock.now_utc_ns() < delivery.due_utc_ns:
                    await self.waiter.wait_until(
                        clock.monotonic_ns() + delivery.due_utc_ns - clock.now_utc_ns()
                    )
                current = self._clock()
                event = delivery.event
                stamp = EventStamp(
                    scope=self.scope,
                    received_mono_ns=current.monotonic_ns(),
                    received_utc_ns=current.now_utc_ns(),
                    event_time_ms=event.stamp.event_time_ms,
                    transaction_time_ms=event.stamp.transaction_time_ms,
                )
                yield type(event).model_validate(
                    {**event.model_dump(mode="python"), "stamp": stamp}, strict=True
                )
            await self.store.acknowledge(
                self.scope, sequence=saved.sequence, expected_revision=revision
            )
            cursor = self.store.cursor(self.scope)
            if cursor is None:
                raise RuntimeError("committed event cursor unavailable")
            sequence, revision = cursor
