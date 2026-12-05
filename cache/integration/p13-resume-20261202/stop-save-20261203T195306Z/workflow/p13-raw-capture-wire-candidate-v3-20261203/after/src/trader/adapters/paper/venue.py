"""Keyless Paper ports: detached shared Core -> original FULL commit -> reply/events.

No DispatchToken, PAPER risk-root restoration or LIVE permission is issued here.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from typing import TYPE_CHECKING, Literal, Protocol, cast, overload, runtime_checkable

from trader.adapters.paper.gap_replay import (
    GapReadBudget,
    PaperGapDeadlineStore,
    PaperGapFundingHistory,
    PaperGapFundingSource,
    PaperGapHistoryLoader,
    PaperGapReconstruction,
)
from trader.adapters.paper.market import PaperMarket, PaperMarketUnavailableError
from trader.adapters.paper.settings import PaperSettings
from trader.adapters.paper.state import (
    PaperOperationClock,
    apply_observation,
    capture_engine,
    restore_engine,
)
from trader.adapters.paper.wire import PaperWire, WirePlan
from trader.risk.native_paper import _native_paper_economic_access
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import MarginType, PositionSide, WorkingType
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.guard_wire import GateOrigin
from trader_domain.outcomes import (
    HTTP_OK,
    ClassifiedOutcome,
    ClassifiedWriteOutcome,
    OutcomeClass,
    TransportPhase,
    classify_read_outcome,
    classify_write_outcome,
)
from trader_domain.paper_gap import PaperGapHistory, PaperGapHistoryUnavailableError
from trader_domain.paper_native_flat import NativeFlatCapital
from trader_domain.paper_ports import (
    PAPER_GAP_FORMAT,
    PAPER_QUEUE_FORMAT,
    PAPER_QUEUE_MODEL,
    PaperDelivery,
    PaperEngineRecord,
    PaperIntentContext,
    PaperIntentSource,
    PaperSaved,
    PaperState,
    PaperStore,
    PaperTransition,
    encode_state,
    native_facts,
    project_algo,
    project_fill,
    project_order,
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
from trader_domain.venue_core import (
    CoreAlgo,
    CoreFill,
    CoreOrder,
    CoreTrade,
    VenueCore,
    VenueRefusal,
)
from trader_domain.venue_gap import GapReplayCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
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
    from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterable, Mapping
    from types import FunctionType

    from pydantic import BaseModel

    from trader.adapters.paper.market import CapturedMarketInputs
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.market_ports import Waiter
    from trader_domain.paper_financial import PaperFinancialStore
    from trader_domain.paper_ports import Operation, ReplyKind
    from trader_domain.risk_inputs import BracketTable
    from trader_domain.risk_money import LiquidationStatus
    from trader_domain.venue_profile import VenueProfile

_ZERO = Decimal(0)
_WORKING = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
_HTTP_REFUSED = 400
_NOT_FOUND = -2013
_NOT_WORKING = -2011
_INVALID = -2010
type WriteRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


@runtime_checkable
class _PaperTradeDeadlineStore(Protocol):
    async def operation_with_deadline(
        self, scope: VenueScope, operation_id: str, *, deadline_ns: int
    ) -> PaperSaved | None: ...


class _NativeGenesisSource(Protocol):
    """The native Source lifecycle used by this adapter, without service imports."""

    async def latest(self, venue: PaperVenue) -> PaperSaved | None: ...
    async def install(self, venue: PaperVenue, saved: PaperSaved) -> None: ...
    def enroll(self, venue: PaperVenue, transition: PaperTransition) -> None: ...
    def retire_transition(self, transition: PaperTransition) -> None: ...


def _economic_access(store: object) -> tuple[object | None, dict[str, FunctionType]]:
    return _native_paper_economic_access(store)


@asynccontextmanager
async def _economic_lock(venue: PaperVenue) -> AsyncIterator[None]:
    source, methods = _economic_access(venue.store)
    if source is None:
        async with venue._lock:  # noqa: SLF001 -- Original legacy lock; native branch borrows its actual retained owner.
            yield
    else:
        # The retained Source Task already owns THIS actual lock. This context
        # neither reacquires nor releases it; unresolved FULL debt keeps it held.
        methods["check_economic_lock"](source, venue)
        yield


def _total(values: Iterable[Decimal]) -> Decimal:
    with localcontext(Context(prec=400)):
        return sum(values, _ZERO)


def _model_json(value: BaseModel) -> str:
    return canonical_json(
        plain_object(loads_strict(value.model_dump_json(warnings="error").encode("utf-8")))
    )


class _LocalRefusalError(Exception):
    """A local failure before this operation's commit; E1 classifies it NOT_SENT."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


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
        *,
        financial_store: PaperFinancialStore | None = None,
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
        if (settings.financial_policy_sha256 is None) != (financial_store is None):
            raise ValueError("explicit financial policy and original Store port required together")
        if financial_store is not None and id(financial_store) != id(store):
            raise ValueError("financial and native Paper ports must use the same original Store")
        self.financial_store = financial_store
        self._lock = asyncio.Lock()
        self._gap_commits: dict[str, asyncio.Task[PaperSaved]] = {}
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
        source, methods = _economic_access(self.store)
        if source is not None:
            captured = methods["market_operation_clock"](source, self)
            if captured is not None:
                if type(captured) is not PaperOperationClock:
                    raise ValueError("PAPER_MARKET_ORIGINAL_CLOCK_REQUIRED")
                return captured
        return self.market.capture_clock()

    def _install(self, saved: PaperSaved) -> None:
        # Store has already validated these typed bytes at commit or durable read.
        # Reuse its immutable state; keep the actual restore/configuration checks below.
        state = saved.transition.state
        if state.scope != self.scope or {r.profile.key for r in state.engines} != {
            r.key for r in self.settings.profiles
        }:
            raise ValueError("restored configuration scope/instrument set changed")
        genesis = self.store.operation(self.scope, "GENESIS")
        expected = sha256(_model_json(self.settings).encode("ascii")).hexdigest()
        if genesis is None or genesis.transition.input_digest != expected:
            raise ValueError("original complete Paper configuration changed across restart")
        source, methods = _economic_access(self.store)
        if saved.transition.operation == "RESERVATION_RETIRED":
            # No venue operation issued this row (EXPIRY-REPUBLISHES-ECONOMIC-20261122): it
            # repeats an installed state; the clock below only checks that it restores.
            clock = self.market.capture_clock()
        else:
            captured = (
                None if source is None else methods["economic_install_clock"](source, self, saved)
            )
            clock = self._clock() if captured is None else captured
        for record in state.engines:
            self._restore(record, clock)
        self._saved, self._state = saved, state

    def adopt_retired(self, saved: PaperSaved) -> None:
        """Install the repository's RESERVATION_RETIRED row (EXPIRY-REPUBLISHES-ECONOMIC-20261122).

        That row repeats this venue's installed state at the next revision, committed by the
        expiry or NOT_SENT FULL rather than by a venue operation; only the installed row moves.
        """
        installed, state = self._saved, self._state
        if (
            installed is None
            or state is None
            or saved.transition.operation != "RESERVATION_RETIRED"
            or saved.transition.scope != self.scope
            or saved.transition.expected_revision != installed.revision
            or encode_state(saved.transition.state) != encode_state(state)
        ):
            raise ValueError("PAPER_RETIRED_ROW_NOT_THE_INSTALLED_SUCCESSOR")
        self._saved = saved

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

    def _genesis_source(self) -> _NativeGenesisSource | None:
        native = any(type(row) is NativeFlatCapital for row in self.settings.capital)
        source = getattr(self.store, "_native_flat_ports", None) if native else None
        if native and source is None:
            raise ValueError("native flat genesis requires the original financial Source")
        return cast("_NativeGenesisSource | None", source)

    async def _load(self) -> PaperState | None:
        """The committed state, installed when the store moved; None before GENESIS."""
        source = self._genesis_source()
        if source is None:
            current = self.store.latest(self.scope)
        else:
            current = await source.latest(self)
        if current is not None and (
            self._saved is None or current.revision != self._saved.revision
        ):
            if source is None:
                self._install(current)
            else:
                await source.install(self, current)
        return self._state

    async def _genesis(self, clock: PaperOperationClock) -> PaperState:
        state = await self._load()
        if state is not None:
            return state
        source = self._genesis_source()
        capital = {row.key: row for row in self.settings.capital}
        engines = tuple(
            capture_engine(
                VenueCore(
                    profile,
                    clock,
                    wallet=capital[profile.key].wallet,
                    isolated_collateral=capital[profile.key].isolated_collateral,
                    leverage=capital[profile.key].leverage,
                    native_flat_pool=type(capital[profile.key]) is NativeFlatCapital,
                ),
                book_update_id=None,
                mark_event_ms=None,
                captured_utc_ns=clock.now_utc_ns(),
            )
            for profile in self.settings.profiles
        )
        state = PaperState(
            format_version=PAPER_QUEUE_FORMAT
            if self.settings.fill_model_version == PAPER_QUEUE_MODEL
            else 1,
            fill_model_version=self.settings.fill_model_version,
            calibration="UNCALIBRATED",
            scope=self.scope,
            engines=engines,
            contexts=(),
            wire_counter=0,
        )
        transition = PaperTransition(
            format_version=state.format_version,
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
        if source is None:
            self._install(await self.store.commit(transition))
        else:
            source.enroll(self, transition)
            try:
                saved = await self.store.commit(transition)
                await source.install(self, saved)
            finally:
                source.retire_transition(transition)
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
        return project_order(core.profile, row)

    def _algo(self, core: VenueCore, row: CoreAlgo) -> VenueAlgo:
        return project_algo(core.profile, row)

    def _fill(self, core: VenueCore, row: CoreFill, index: int) -> VenueFill:
        return project_fill(core.profile, row, index, tuple(core.orders.values()))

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

    def _pool_event_wallet(self, core: VenueCore, cores: dict[InstrumentKey, VenueCore]) -> Decimal:
        if core.native_allocation is None:
            return _total(
                c.wallet
                for c in cores.values()
                if c.profile.margin_asset == core.profile.margin_asset
            )
        capital = {row.key: row for row in self.settings.capital}
        selected = [
            c for c in cores.values() if c.profile.margin_asset == core.profile.margin_asset
        ]
        references = {capital[c.profile.key].wallet for c in selected}
        if len(references) != 1 or any(c.native_allocation is None for c in selected):
            raise ValueError("native pool event requires one genuine common accounting reference")
        base = next(iter(references))
        return _total([base, _total(c.wallet - base for c in selected)])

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
                    wallet_balance=self._pool_event_wallet(core, cores),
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
                indexed_fills = tuple(
                    (index, fill)
                    for index, fill in enumerate(core.fills, start=1)
                    if fill.order_id == row.order_id
                )
                for count, (index, fill) in enumerate(indexed_fills[seen:], start=seen + 1):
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

    def _transition(
        self,
        before: PaperState,
        cores: dict[InstrumentKey, VenueCore],
        records: dict[InstrumentKey, PaperEngineRecord],
        clock: PaperOperationClock,
        plan: WirePlan,
        commit: _Commit,
        *,
        expected_revision: int,
    ) -> PaperTransition:
        state = PaperState(
            format_version=before.format_version,
            fill_model_version=before.fill_model_version,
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
        # Constructors validate these native facts once. The Writer canonically encodes
        # the transition in its original FULL; durable readers strictly decode actual bytes.
        # Do not add an own-state encode/decode round trip on the event loop.
        orders, fills = native_facts(state)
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
        return PaperTransition(
            format_version=state.format_version,
            scope=self.scope,
            operation_id=commit.operation_id,
            operation=commit.operation,
            input_digest=commit.input_digest,
            expected_revision=expected_revision,
            utc_ns=clock.now_utc_ns(),
            state=state,
            orders=orders,
            fills=fills,
            events=delivery,
            wire_fault=plan.fault,
            reply_kind=commit.reply_kind,
            reply_json=commit.reply_json,
        )

    async def _commit_transition(
        self,
        transition: PaperTransition,
        *,
        monotone: bool = False,
        deadline_ns: int | None = None,
    ) -> PaperSaved:
        source, methods = _economic_access(self.store)
        if source is not None:
            methods["enroll_economic"](source, self, transition)
        if deadline_ns is None:
            saved = await self.store.commit(transition)
        elif isinstance(self.store, PaperGapDeadlineStore):
            saved = await self.store.commit_with_deadline(transition, deadline_ns=deadline_ns)
        else:
            raise PaperGapHistoryUnavailableError("deadline-bound original Store unavailable")
        if source is None:
            if monotone:
                self._install_gap_current()
            else:
                self._install(saved)
        else:
            methods["economic_installed"](source, self, saved)
        return saved

    async def _persist(
        self,
        before: PaperState,
        cores: dict[InstrumentKey, VenueCore],
        records: dict[InstrumentKey, PaperEngineRecord],
        clock: PaperOperationClock,
        plan: WirePlan,
        commit: _Commit,
    ) -> PaperSaved:
        transition = self._transition(
            before,
            cores,
            records,
            clock,
            plan,
            commit,
            expected_revision=0 if self._saved is None else self._saved.revision,
        )
        return await self._commit_transition(transition)

    def _install_gap_current(self) -> None:
        current = self.store.latest(self.scope)
        if current is None:
            raise PaperGapHistoryUnavailableError("acknowledged gap Store cut unavailable")
        # No await between reading the current cache and monotone installation.
        installed = self._saved
        if installed is None or current.revision > installed.revision:
            self._install(current)

    def _prepare(
        self,
        before: PaperState,
        clock: PaperOperationClock,
        plan: WirePlan,
        *,
        captured: Mapping[InstrumentKey, CapturedMarketInputs] | None = None,
    ) -> tuple[dict[InstrumentKey, VenueCore], dict[InstrumentKey, PaperEngineRecord]]:
        cores = self._cores(before, clock)
        records = {row.profile.key: row for row in before.engines}
        for key, core in cores.items():
            values = dict(core.profile)
            values["key"] = core.profile.key
            values["latency_ns"] = plan.rtt_ns
            core.profile = type(core.profile).model_validate(values, strict=True)
            if captured is not None and (key not in captured or captured[key] is None):
                raise PaperMarketUnavailableError(
                    "captured market is unavailable for configured key"
                )
            observation = self.market.observation(
                core.profile,
                records[key],
                clock,
                max_age_ns=self.settings.market_max_age_ns,
                captured=None if captured is None else captured[key],
            )
            apply_observation(
                core,
                observation.frame,
                new_book=observation.new_book,
                book_sequence=observation.book_update_id,
            )
            records[key] = capture_engine(
                core,
                book_update_id=observation.book_update_id,
                mark_event_ms=observation.mark_event_ms,
                contract_event_ms=observation.contract_event_ms,
                captured_utc_ns=clock.now_utc_ns(),
            )
        return cores, records

    @staticmethod
    def _quiet(before: PaperState, records: dict[InstrumentKey, PaperEngineRecord]) -> bool:
        """Only the observation instant moved: the same market inputs and engine economics.

        The frame's sequence and instant, the engine clock, the capture instant and the
        measured latency are re-derived by the next operation from its own observation.
        """
        instant = {"profile", "frame", "last_time_ns", "captured_utc_ns"}
        for old in before.engines:
            new = records[old.profile.key]
            if old.frame is None or new.frame is None:
                return False
            if (
                replace(new.frame, sequence=old.frame.sequence, utc_ns=old.frame.utc_ns)
                != old.frame
            ):
                return False
            if any(
                getattr(old.profile, name) != getattr(new.profile, name)
                for name in type(old.profile).model_fields
                if name != "latency_ns"
            ) or any(
                getattr(old, name) != getattr(new, name)
                for name in type(old).model_fields
                if name not in instant
            ):
                return False
        return True

    async def refresh(self) -> PaperSaved:
        """Commit one market observation, or nothing when it changed nothing durable.

        A no-op refresh (no financial owner bound, only the observation instant moved and
        no native event) commits no row and consumes no wire counter, so its fault decision
        stays with the next committed operation. With a financial owner every refresh still
        commits: it is that owner's clock tick.
        """
        async with _economic_lock(self):
            before = await self._load()
            if before is None:
                before = await self._genesis(self._clock())
            # A2-CLOCK-AT-READ-20261120: the operation clock is taken after every await, in
            # the same synchronous section as the market read below, so no publication the
            # read sees can be newer than it (a clock taken before an awaited Store read was
            # ~0.46 s older than the live view and refused its newer top/contract prices).
            clock = self._clock()
            plan = self._plan(before, clock)
            cores, records = self._prepare(before, clock, plan)
            if (
                self.financial_store is None
                and self._saved is not None
                and self._quiet(before, records)
                and not self._events(before, cores, clock)
            ):
                return self._saved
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

    def observation_keys(self) -> tuple[InstrumentKey, ...]:
        """Read the installed observation scope without loading the Store."""
        state = self._state
        if state is not None:
            return tuple(row.profile.key for row in state.engines)
        return tuple(row.key for row in self.settings.profiles)

    def _trade_identity(self, key: InstrumentKey, trade: CoreTrade) -> tuple[str, str]:
        profile = self._profile(key)
        if type(trade) is not CoreTrade or profile.maker_queue is None:
            raise ValueError("original typed trade and explicit FM2 policy required")
        identity = f"MARKET_TRADE:{key.text}:{trade.sequence}"
        digest = sha256(
            canonical_json(
                (
                    key.text,
                    trade.sequence,
                    trade.event_utc_ns,
                    trade.price,
                    trade.quantity,
                    trade.aggressor.value,
                    trade.source_event_ref,
                )
            ).encode("ascii")
        ).hexdigest()
        return identity, digest

    @staticmethod
    def _checked_trade_receipt(duplicate: PaperSaved | None, digest: str) -> PaperSaved | None:
        if duplicate is not None and duplicate.transition.input_digest != digest:
            raise ValueError("trade identity changed its original input")
        return duplicate

    def _trade_receipt(self, identity: str, digest: str) -> PaperSaved | None:
        return self._checked_trade_receipt(self.store.operation(self.scope, identity), digest)

    async def _deadline_trade_receipt(
        self, identity: str, digest: str, *, deadline_ns: int
    ) -> PaperSaved | None:
        if not isinstance(self.store, _PaperTradeDeadlineStore):
            raise PaperMarketUnavailableError("deadline-bound original receipt Store unavailable")
        duplicate = await self.store.operation_with_deadline(
            self.scope, identity, deadline_ns=deadline_ns
        )
        return self._checked_trade_receipt(duplicate, digest)

    def trade_receipt(self, key: InstrumentKey, trade: CoreTrade) -> PaperSaved | None:
        """Read the original checked receipt without a new capture, match or install."""
        return self._trade_receipt(*self._trade_identity(key, trade))

    async def trade_receipt_with_deadline(
        self, key: InstrumentKey, trade: CoreTrade, *, deadline_ns: int
    ) -> PaperSaved | None:
        """Read the same original receipt asynchronously within its owner's H."""
        identity, digest = self._trade_identity(key, trade)
        return await self._deadline_trade_receipt(identity, digest, deadline_ns=deadline_ns)

    async def observe_trade(
        self,
        key: InstrumentKey,
        trade: CoreTrade,
        *,
        captured: Mapping[InstrumentKey, CapturedMarketInputs] | None = None,
        deadline_ns: int | None = None,
    ) -> PaperSaved:
        """Consume one original ordered print through the existing durable PAPER path.

        The market owner supplies original sequence/provenance in delivery order. This
        boundary does not subscribe to or reconstruct a coalesced display stream.
        Explicit captured inputs replace latest reads for every prepared key. The
        mapping is detached before Store/lock awaits; the original DTOs are frozen.
        Receipt capture and attribution remain the original producer's job.
        """
        identity, digest = self._trade_identity(key, trade)
        if deadline_ns is not None:
            if type(deadline_ns) is not int or deadline_ns < 0:
                raise ValueError("original absolute trade receipt deadline required")
            if not isinstance(self.store, _PaperTradeDeadlineStore):
                raise PaperMarketUnavailableError(
                    "deadline-bound original receipt Store unavailable"
                )
        captured_inputs = None if captured is None else dict(captured)
        async with _economic_lock(self):
            before = await self._load()
            if before is None:
                before = await self._genesis(self._clock())
            duplicate = (
                self._trade_receipt(identity, digest)
                if deadline_ns is None
                else await self._deadline_trade_receipt(
                    identity, digest, deadline_ns=deadline_ns
                )
            )
            if duplicate is not None:
                return duplicate
            clock = self._clock()
            plan = self._plan(before, clock)
            cores, records = self._prepare(before, clock, plan, captured=captured_inputs)
            cores[key].observe_trade(trade)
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

    def _gap_duplicate(self, request: PaperGapReconstruction) -> tuple[str, str, PaperSaved | None]:
        window, saved = request.window, request.saved
        identity = (
            f"GAP_REPLAY:{window.key.text}:{saved.sequence}:{saved.revision}:"
            f"{window.start_open_ms}:{window.stop_open_ms}"
        )
        digest = sha256(
            canonical_json(
                (
                    window.key.text,
                    saved.event_id,
                    saved.sequence,
                    saved.revision,
                    window.start_open_ms,
                    window.stop_open_ms,
                )
            ).encode("ascii")
        ).hexdigest()
        duplicate = self.store.operation(self.scope, identity)
        if duplicate is not None and (
            duplicate.transition.operation != "GAP_REPLAY"
            or duplicate.transition.input_digest != digest
        ):
            raise ValueError("gap replay identity changed its original request")
        return identity, digest, duplicate

    def _gap_cut(self, request: PaperGapReconstruction) -> PaperSaved:
        actual = self.store.latest(self.scope)
        expected = request.saved
        if (
            actual is None
            or actual.event_id != expected.event_id
            or actual.sequence != expected.sequence
            or actual.revision != expected.revision
            or expected.transition.scope != self.scope
        ):
            raise PaperGapHistoryUnavailableError("gap replay saved cut changed")
        return actual

    async def reconstruct_gap(
        self,
        request: PaperGapReconstruction,
        history: PaperGapHistoryLoader,
        funding: PaperGapFundingSource,
        *,
        deadline_ns: int,
    ) -> PaperSaved:
        """Reconstruct supported P5 whole bars on this same durable Venue.

        This never clears result INCOMPLETE or feed continuity. Native financial
        GAP_REPLAY needs its original Source lease; the existing Source has no
        such operation, so that unavailable path is explicitly refused.
        """
        identity, digest, duplicate = self._gap_duplicate(request)
        if duplicate is not None:
            return duplicate
        pending = self._gap_commits.get(identity)
        if pending is not None:
            return await self._settle_gap(pending)
        source, _methods = _economic_access(self.store)
        if source is not None:
            raise PaperGapHistoryUnavailableError("native GAP_REPLAY Source lease unavailable")
        if not isinstance(self.store, PaperGapDeadlineStore):
            raise PaperGapHistoryUnavailableError("deadline-bound original Store unavailable")
        # Composition supplies the same original clock as the Store owner; H is never renewed.
        budget = GapReadBudget(self.market.clock, deadline_ns, request.bounds)
        budget.check()
        self._profile(request.window.key)
        before = self._gap_cut(request)
        record = next(
            row for row in before.transition.state.engines if row.profile.key == request.window.key
        )
        if (
            record.profile.maker_queue is not None
            or record.profile.external_match is not None
            or request.window.start_open_ms * 1_000_000 != record.last_time_ns
            or not request.window.count
        ):
            raise PaperGapHistoryUnavailableError(
                "P5 whole-minute original cut required; partial/FM2 replay unavailable"
            )
        async with asyncio.timeout(budget.remaining()):
            actual = await history.read(request.window, budget=budget)
            budget.check()
            prints = await funding.read(
                request.window,
                deadline_ns=deadline_ns,
                max_prints=request.bounds.max_funding_prints,
            )
            budget.check()
        if (
            prints is None
            or prints.window != request.window
            or type(prints.prints) is not tuple
            or len(prints.prints) > request.bounds.max_funding_prints
        ):
            raise PaperGapHistoryUnavailableError("complete actual funding window unavailable")
        task = self._gap_commits.get(identity)
        if task is None:
            task = asyncio.create_task(
                self._apply_gap(request, actual, prints, budget, identity, digest)
            )
            self._gap_commits[identity] = task
        try:
            return await self._settle_gap(task)
        finally:
            if self._gap_commits.get(identity) is task:
                del self._gap_commits[identity]

    @staticmethod
    async def _settle_gap(task: asyncio.Task[PaperSaved]) -> PaperSaved:
        """A dispatched original FULL/installation is owned through cancellation."""
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                if cancelled is None:
                    cancelled = error
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "gap replay cancellation and original FULL failure", [cancelled, error]
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return result

    async def _apply_gap(
        self,
        request: PaperGapReconstruction,
        actual: PaperGapHistory,
        prints: PaperGapFundingHistory,
        budget: GapReadBudget,
        identity: str,
        digest: str,
    ) -> PaperSaved:
        # Loader/funding I/O finished outside the original serialization section.
        record = next(
            row
            for row in request.saved.transition.state.engines
            if row.profile.key == request.window.key
        )
        _identity, _digest, duplicate = self._gap_duplicate(request)
        if duplicate is not None:
            return duplicate
        budget.check()
        saved = self._gap_cut(request)
        before_state = saved.transition.state
        clock = self._clock()
        capital = next(row for row in self.settings.capital if row.key == request.window.key)
        original = self._restore(record, clock).export_state()
        core = GapReplayCore.restore_snapshot(
            original,
            clock,
            initial_wallet=capital.wallet,
            initial_collateral=capital.isolated_collateral,
            initial_leverage=capital.leverage,
        )
        result = core.replay_gap(actual, prints.prints)
        budget.check()
        cores = self._cores(saved.transition.state, clock)
        cores[request.window.key] = VenueCore.restore_snapshot(
            result.snapshot,
            clock,
            initial_wallet=capital.wallet,
            initial_collateral=capital.isolated_collateral,
            initial_leverage=capital.leverage,
        )
        upgraded = PaperState(
            format_version=PAPER_GAP_FORMAT,
            fill_model_version=before_state.fill_model_version,
            calibration=before_state.calibration,
            scope=before_state.scope,
            engines=before_state.engines,
            contexts=before_state.contexts,
            wire_counter=before_state.wire_counter,
        )
        plan = self._plan(upgraded, clock)
        budget.check()
        transition = self._transition(
            upgraded,
            cores,
            {row.profile.key: row for row in before_state.engines},
            clock,
            plan,
            commit=_Commit(
                operation="GAP_REPLAY",
                operation_id=identity,
                input_digest=digest,
                reply_kind="NONE",
                reply_json="null",
                contexts=before_state.contexts,
            ),
            expected_revision=request.saved.revision,
        )
        acknowledged = await self._commit_transition(
            transition, monotone=True, deadline_ns=budget.deadline_ns
        )
        # ACK/install is retained before a late expiry is propagated.
        budget.check()
        return acknowledged

    def _classified[T](
        self, outcome: ClassifiedWriteOutcome, cause: str, snapshot: T | None = None
    ) -> VenueResult[T]:
        """One E1 classification; the rule keeps E1's and names the Paper cause after it."""
        return VenueResult(
            replace(outcome, rule=f"{outcome.rule}:paper:{cause}"),
            snapshot if outcome.data_trustworthy else None,
        )

    def _venue_answer[T](
        self, cause: str, snapshot: T | None = None, *, code: int | None = None
    ) -> VenueResult[T]:
        """The venue's answer through E1, as the Sim gives it: HTTP 200, or a 400 refusal
        with its native code (-4116, -2011, -2013, -5027 STATE_CONFLICT; -5022... REJECTED)."""
        outcome = classify_write_outcome(
            segment=self.scope.segment,
            http_status=HTTP_OK if code is None else _HTTP_REFUSED,
            exchange_code=code,
        )
        return self._classified(outcome, cause, snapshot)

    def _local_refusal[T](self, cause: str) -> VenueResult[T]:
        """A local refusal before this operation's commit through E1: NOT_SENT, never raw."""
        return self._classified(
            classify_write_outcome(segment=self.scope.segment, local_refused=True), cause
        )

    def _local_clock(self, deadline_ns: int) -> PaperOperationClock:
        try:
            source, methods = _economic_access(self.store)
            captured = None if source is None else methods["setting_operation_clock"](source, self)
            clock = self._clock() if captured is None else captured
        except ValueError as error:
            raise _LocalRefusalError("exchange_time_unavailable") from error
        if clock.monotonic_ns() >= deadline_ns:
            raise _LocalRefusalError("deadline")
        return clock

    async def _local_plan(
        self, deadline_ns: int
    ) -> tuple[PaperState, PaperOperationClock, WirePlan]:
        try:
            initial_clock = self._clock()
        except ValueError as error:
            raise _LocalRefusalError("exchange_time_unavailable") from error
        try:
            before = await self._genesis(initial_clock)
        except ValueError as error:
            raise _LocalRefusalError("genesis_refused") from error
        # The Store load above yields to live market producers. Capture the operation
        # instant after it, in the same synchronous section as _prepare's market read.
        clock = self._local_clock(deadline_ns)
        try:
            return before, clock, self._plan(before, clock)
        except ValueError as error:
            raise _LocalRefusalError("measured_rtt_unavailable") from error

    def _wire_fault[T](self, cause: str, phase: TransportPhase) -> VenueResult[T]:
        """An injected wire fault through E1: CONNECT is NOT_SENT, a lost reply INDETERMINATE."""
        return self._classified(
            classify_write_outcome(segment=self.scope.segment, fault_phase=phase), cause
        )

    def _dispatch_id(self, key: DispatchKey) -> str:
        return sha256(
            canonical_json(
                ("PAPER_DISPATCH_V1", key.intent_id, key.purpose.value, key.attempt, key.slice)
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
            return self._wire_fault("original_not_sent", TransportPhase.CONNECT)
        snapshot = reply_type.model_validate_json(saved.transition.reply_json, strict=True)
        code = self._matching_refusal(saved, snapshot)
        if code is not None:
            return self._venue_answer("original_matching_refusal", code=code)
        return self._venue_answer("original_committed_result", snapshot)

    @staticmethod
    def _matching_refusal(saved: PaperSaved, value: object) -> int | None:
        if not isinstance(value, VenueOrder) or value.status is not OrderStatus.REJECTED:
            return None
        matches = [
            row
            for engine in saved.transition.state.engines
            if engine.profile.key == value.key
            for row in engine.orders
            if row.order_id == value.order_id
        ]
        if len(matches) != 1 or type(matches[0].rejection_code) is not int:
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

    async def _write[T: (VenueOrder, VenueAlgo, VenueConfig)](  # noqa: C901, PLR0912 -- Preserve original physical write body with one narrow existing-entry cancel preparation.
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
            source, methods = _economic_access(self.store)
            if (
                source is not None
                and isinstance(request, (OrderRequest, AlgoRequest))
                and methods["protection_in_task"](source, self, token, request, deadline_ns)
            ):
                methods["require_protection_envelope"](source, self, token, request, deadline_ns)
            else:
                if (
                    source is None
                    or operation != "SUBMIT_ORDER"
                    or type(request) is not OrderRequest
                ):
                    raise ValueError("Paper cannot accept a LIVE envelope")
                methods["require_primary_envelope"](source, self, token, request, deadline_ns)
        request = type(request).model_validate(request, strict=True)
        self._profile(request.key)
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("native monotonic deadline required")
        async with _economic_lock(self):
            try:
                native, methods = _economic_access(self.store)
                identity = self._dispatch_id(request.dispatch_key)
                digest = sha256(
                    canonical_json((operation, _model_json(request))).encode("ascii")
                ).hexdigest()
                prior = (
                    self.store.operation(self.scope, identity)
                    if native is None
                    else await methods["economic_operation"](native, self, identity)
                )
                if prior is not None:
                    self._local_clock(deadline_ns)
                    if prior.transition.input_digest != digest:
                        # Paper's own durable dispatch identity, not a venue answer: a changed
                        # request under an identity that already has a durable outcome.
                        return VenueResult(
                            ClassifiedWriteOutcome(
                                OutcomeClass.STATE_CONFLICT,
                                "paper:dispatch_input_changed",
                                segment=self.scope.segment,
                                reason_code=RiskCode.STATE_CONFLICT,
                            ),
                            None,
                        )
                    return self._duplicate(prior, reply_type)
                before, clock, plan = await self._local_plan(deadline_ns)
                if native is not None:
                    methods["capture_economic_clock"](native, self, clock)
            except _LocalRefusalError as refusal:
                return self._local_refusal(refusal.cause)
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
                return self._wire_fault("injected_before_send", TransportPhase.CONNECT)
            try:
                if (
                    operation == "CANCEL_ORDER"
                    and type(request) is CancelRequest
                    and request.dispatch_key.purpose is DispatchPurpose.CANCEL_ENTRY
                ):
                    # This exit identifies an existing order, not a new quote. Do
                    # not match a stale/missing frame before cancelling that order.
                    cores = self._cores(before, clock)
                    records = {row.profile.key: row for row in before.engines}
                else:
                    cores, records = self._prepare(before, clock, plan)
                contexts = self._context(before, request)
                snapshot = action(cores[request.key])
                reply = _model_json(snapshot)
            except (ValueError, KeyError) as refusal:
                # A VenueRefusal carries its native venue code (-4116, -2011, -2013, -5025,
                # -5027); any other refusal of the request or market state is -2010.
                native = isinstance(refusal, VenueRefusal)
                return self._venue_answer(
                    "venue_refusal" if native else "invalid_request_or_market_state",
                    code=refusal.code if isinstance(refusal, VenueRefusal) else _INVALID,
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
            return self._wire_fault("committed_reply_lost", TransportPhase.READ)
        code = self._matching_refusal(saved, snapshot)
        if code is not None:
            return self._venue_answer("matching_refusal", code=code)
        return self._venue_answer(
            "durable_reply",
            reply_type.model_validate_json(saved.transition.reply_json, strict=True),
        )

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        source, methods = _economic_access(self.store)
        if (
            source is not None
            and type(request) is OrderRequest
            and request.envelope is not None
            and request.envelope.origin is GateOrigin.SYSTEM
        ):
            if not methods["protection_in_task"](source, self, token, request, deadline_ns):
                return cast(
                    "VenueResult[VenueOrder]",
                    await methods["submit_protection"](
                        source, self, token, request, deadline_ns=deadline_ns
                    ),
                )
            return await self._write(
                "SUBMIT_ORDER",
                token,
                request,
                deadline_ns,
                lambda core: self._order(
                    core,
                    core.accept(
                        methods["protection_order_data"](source, self, token, request, deadline_ns)
                    ),
                ),
                VenueOrder,
            )
        if source is not None and not methods["economic_in_task"](
            source, self, token, request, deadline_ns
        ):
            return cast(
                "VenueResult[VenueOrder]",
                await methods["submit_economic"](
                    source, self, token, request, deadline_ns=deadline_ns
                ),
            )
        if source is not None and type(request) is OrderRequest and request.envelope is not None:
            return await self._write(
                "SUBMIT_ORDER",
                token,
                request,
                deadline_ns,
                lambda core: self._order(
                    core,
                    core.accept(
                        methods["primary_order_data"](source, self, token, request, deadline_ns)
                    ),
                ),
                VenueOrder,
            )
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
        source, methods = _economic_access(self.store)
        if source is not None:
            if not methods["protection_in_task"](source, self, token, request, deadline_ns):
                return cast(
                    "VenueResult[VenueAlgo]",
                    await methods["submit_protection"](
                        source, self, token, request, deadline_ns=deadline_ns
                    ),
                )
            return await self._write(
                "SUBMIT_ALGO",
                token,
                request,
                deadline_ns,
                lambda core: self._algo(
                    core,
                    core.conditional(
                        methods["protection_algo_data"](source, self, token, request, deadline_ns)
                    ),
                ),
                VenueAlgo,
            )
        return await self._write(
            "SUBMIT_ALGO",
            token,
            request,
            deadline_ns,
            lambda core: self._algo(core, core.conditional(request)),
            VenueAlgo,
        )

    @staticmethod
    def _client_id(row: CoreOrder | CoreAlgo) -> str:
        """The client id the venue reports: an exchange liquidation row answers only to its
        own native id, never to the own client id of the order its typed template came from."""
        if isinstance(row, CoreOrder) and row.ownership is not Ownership.OWN:
            return row.order_id
        return row.request.client_id

    def _target(self, core: VenueCore, request: CancelRequest | AmendRequest, *, algo: bool) -> str:
        # As the Sim (FakeBinance _find_order): a reused client id targets its latest row, and
        # an unknown target is the venue's -2013, an E1 STATE_CONFLICT.
        rows: dict[str, CoreOrder] | dict[str, CoreAlgo] = core.algos if algo else core.orders
        matches = [
            identity
            for identity, row in rows.items()
            if (request.client_id is None or self._client_id(row) == request.client_id)
            and (request.venue_order_id is None or identity == request.venue_order_id)
        ]
        if not matches:
            raise VenueRefusal(_NOT_FOUND, "the target does not exist")
        return matches[-1]

    def _cancel(self, core: VenueCore, request: CancelRequest) -> VenueOrder:
        identity = self._target(core, request, algo=False)
        if core.orders[identity].status not in _WORKING:
            # Binance -2011 "Unknown order sent": a terminal order is never re-cancelled.
            raise VenueRefusal(_NOT_WORKING, "only a working order can be cancelled")
        return self._order(core, core.cancel(identity))

    def _cancel_algo(self, core: VenueCore, request: CancelRequest) -> VenueAlgo:
        identity = self._target(core, request, algo=True)
        if core.algos[identity].status is not AlgoStatus.NEW:
            raise VenueRefusal(_NOT_WORKING, "only a working conditional can be cancelled")
        return self._algo(core, core.cancel_conditional(identity))

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        if request.store is not OrderStore.ORDER:
            raise ValueError("normal store required")
        source, methods = _economic_access(self.store)
        if source is not None:
            if not methods["protection_in_task"](source, self, token, request, deadline_ns):
                return cast(
                    "VenueResult[VenueOrder]",
                    await methods["submit_protection"](
                        source, self, token, request, deadline_ns=deadline_ns
                    ),
                )
            methods["require_protection_envelope"](source, self, token, request, deadline_ns)
        return await self._write(
            "CANCEL_ORDER",
            token,
            request,
            deadline_ns,
            lambda core: self._cancel(core, request),
            VenueOrder,
        )

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        if request.store is not OrderStore.ALGO:
            raise ValueError("conditional store required")
        source, methods = _economic_access(self.store)
        if source is not None:
            if not methods["protection_in_task"](source, self, token, request, deadline_ns):
                return cast(
                    "VenueResult[VenueAlgo]",
                    await methods["submit_protection"](
                        source, self, token, request, deadline_ns=deadline_ns
                    ),
                )
            methods["require_protection_envelope"](source, self, token, request, deadline_ns)
        return await self._write(
            "CANCEL_ALGO",
            token,
            request,
            deadline_ns,
            lambda core: self._cancel_algo(core, request),
            VenueAlgo,
        )

    def _amend(self, core: VenueCore, request: AmendRequest) -> VenueOrder:
        if not core.profile.capabilities.amend:
            raise ValueError("amend is not supported by this explicit Paper profile")
        return self._order(
            core,
            core.revise(
                self._target(core, request, algo=False),
                quantity=request.quantity,
                price=request.price,
            ),
        )

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return await self._write(
            "AMEND_ORDER",
            token,
            request,
            deadline_ns,
            lambda core: self._amend(core, request),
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
            if core.native_allocation is None:
                core.leverage = request.leverage
            else:
                core.select_native_leverage(request.leverage)
        elif request.margin_type is not MarginType.ISOLATED or request.leverage is not None:
            raise ValueError("only explicit implemented isolated model accepted")
        return self._config(ConfigKind.SYMBOL_CONFIG, core)

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        source, methods = _economic_access(self.store)
        if source is not None and not methods["economic_in_task"](
            source, self, token, request, deadline_ns
        ):
            return cast(
                "VenueResult[VenueConfig]",
                await methods["submit_setting"](
                    source, self, token, request, deadline_ns=deadline_ns
                ),
            )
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
            leverage=(
                core.leverage
                if core.native_allocation is None
                else core.native_allocation.selected_leverage
            )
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

    @overload
    async def _read[T](
        self,
        deadline_ns: int,
        fetch: Callable[[dict[InstrumentKey, VenueCore]], T],
        *,
        position_facts: Literal[False] = False,
    ) -> VenueResult[T]: ...

    @overload
    async def _read[T](
        self,
        deadline_ns: int,
        fetch: Callable[[dict[InstrumentKey, VenueCore]], tuple[T, LiquidationStatus | None]],
        *,
        position_facts: Literal[True],
    ) -> VenueResult[T]: ...

    async def _read[T](
        self,
        deadline_ns: int,
        fetch: Callable[[dict[InstrumentKey, VenueCore]], T | tuple[T, LiquidationStatus | None]],
        *,
        position_facts: bool = False,
    ) -> VenueResult[T]:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("native monotonic deadline required")
        async with self._lock:
            clock = self._clock()
            if clock.monotonic_ns() >= deadline_ns:
                return VenueResult(ClassifiedOutcome(OutcomeClass.NOT_SENT, "paper:deadline"), None)
            state = await self._genesis(clock)
            liquidation_status = None
            try:
                fetched = fetch(self._cores(state, clock))
                if position_facts:
                    snapshot, liquidation_status = cast(
                        "tuple[T, LiquidationStatus | None]", fetched
                    )
                else:
                    snapshot = cast("T", fetched)
            except KeyError:
                # Binance -2013 "Order does not exist" through E1: STATE_CONFLICT, the only
                # form the E2 absence rule and the E3 recon rule accept as not found.
                return VenueResult(
                    classify_read_outcome(http_status=_HTTP_REFUSED, exchange_code=_NOT_FOUND),
                    None,
                )
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.ACCEPTED, "paper:committed_read"),
                snapshot,
                liquidation_status=liquidation_status,
            )

    def _find_order(self, core: VenueCore, client_id: str) -> VenueOrder:
        # The latest own row answers (as the Sim); an exchange row never answers an own id.
        for row in reversed(tuple(core.orders.values())):
            if self._client_id(row) == client_id:
                return self._order(core, row)
        raise KeyError("normal client id not recorded")

    def _find_algo(self, core: VenueCore, client_id: str) -> VenueAlgo:
        for row in reversed(tuple(core.algos.values())):
            if self._client_id(row) == client_id:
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
        def fetch(
            cores: dict[InstrumentKey, VenueCore],
        ) -> tuple[tuple[VenuePosition, ...], LiquidationStatus | None]:
            keys = self._keys(cores, key)
            positions = []
            liquidation_status = None
            for k in keys:
                c = cores[k]
                status, price = c.liquidation_result()
                positions.append(
                    VenuePosition(
                        scope=self.scope,
                        key=k,
                        family=c.profile.family,
                        signed_quantity=c.quantity,
                        qty_unit=c.profile.qty_unit,
                        entry_price=c.entry_price,
                        mark_price=None if c.frame is None else c.frame.mark_price,
                        liquidation_price=price,
                        leverage=c.leverage,
                        margin_type=MarginType.ISOLATED,
                        margin_asset=c.profile.margin_asset,
                        unrealized_pnl=None
                        if c.frame is None
                        else c.unrealized(c.frame.mark_price),
                        update_time_ms=None if c.frame is None else c.frame.utc_ns // 1_000_000,
                    )
                )
                if key is not None and len(keys) == 1:
                    liquidation_status = status
            return tuple(positions), liquidation_status

        return await self._read(deadline_ns, fetch, position_facts=True)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        def fetch(cores: dict[InstrumentKey, VenueCore]) -> tuple[VenueBalance, ...]:
            if self.financial_store is not None:
                cut = self.financial_store.financial_cut()
                if cut is None or cut.policy_sha256 != self.settings.financial_policy_sha256:
                    raise ValueError("original committed Paper financial policy is unavailable")
                return tuple(
                    VenueBalance(
                        scope=self.scope,
                        asset=row.asset,
                        wallet_balance=row.wallet,
                        available_balance=row.available_cash,
                        unrealized_pnl=row.unrealized_pnl,
                        update_time_ms=cut.inputs.utc_ns // 1_000_000,
                    )
                    for row in cut.pools
                    if row.venue is self.scope.venue_id and row.segment is self.scope.segment
                )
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

    async def _primary_events(
        self, store: object, source: object, methods: dict[str, FunctionType]
    ) -> AsyncGenerator[UserEvent]:
        window = await methods["primary_event_window"](source, self)
        current_source, methods = _economic_access(store)
        if current_source is not source:
            raise ValueError("PAPER_PRIMARY_EVENT_SOURCE_CHANGED")
        previous, batches = methods["primary_event_window_parts"](source, self, window)
        _sequence, revision = (0, None) if previous is None else previous
        for saved in batches:
            for ordinal, delivery in enumerate(saved.transition.events):
                current_source, methods = _economic_access(store)
                if current_source is not source:
                    raise ValueError("PAPER_PRIMARY_EVENT_SOURCE_CHANGED")
                methods["primary_delivery_owner"](source, store, self, caller=True)
                clock = self._clock()
                if clock.now_utc_ns() < delivery.due_utc_ns:
                    await self.waiter.wait_until(
                        clock.monotonic_ns() + delivery.due_utc_ns - clock.now_utc_ns()
                    )
                current_source, methods = _economic_access(store)
                if current_source is not source:
                    raise ValueError("PAPER_PRIMARY_EVENT_SOURCE_CHANGED")
                methods["primary_delivery_owner"](source, store, self, caller=True)
                current = self._clock()
                event = delivery.event
                stamp = EventStamp(
                    scope=self.scope,
                    received_mono_ns=current.monotonic_ns(),
                    received_utc_ns=current.now_utc_ns(),
                    event_time_ms=event.stamp.event_time_ms,
                    transaction_time_ms=event.stamp.transaction_time_ms,
                )
                received = type(event).model_validate(
                    {
                        **{name: getattr(event, name) for name in type(event).model_fields},
                        "stamp": stamp,
                    },
                    strict=True,
                )
                methods["primary_event_received"](source, self, window, saved, ordinal, received)
                yield received
            current_source, methods = _economic_access(store)
            if current_source is not source:
                raise ValueError("PAPER_PRIMARY_EVENT_SOURCE_CHANGED")
            methods["primary_batch_completed"](source, self, window, saved)
            await self.store.acknowledge(
                self.scope, sequence=saved.sequence, expected_revision=revision
            )
            current_source, methods = _economic_access(store)
            if current_source is not source:
                raise ValueError("PAPER_PRIMARY_EVENT_SOURCE_CHANGED")
            cursor = await methods["primary_event_cursor"](source, self)
            if cursor is None:
                raise RuntimeError("committed event cursor unavailable")
            _sequence, revision = cursor

    async def events(self) -> AsyncIterator[UserEvent]:
        """At-least-once: actual committed batches, cursor ACK after their last yield."""
        store = self.store
        source, methods = _economic_access(store)
        if source is not None:
            methods["primary_delivery_owner"](source, store, self, caller=True)
            native_events = self._primary_events(store, source, methods)
            try:
                async for event in native_events:
                    yield event
            finally:
                await native_events.aclose()
            return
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
                    {
                        **{name: getattr(event, name) for name in type(event).model_fields},
                        "stamp": stamp,
                    },
                    strict=True,
                )
            await self.store.acknowledge(
                self.scope, sequence=saved.sequence, expected_revision=revision
            )
            cursor = self.store.cursor(self.scope)
            if cursor is None:
                raise RuntimeError("committed event cursor unavailable")
            sequence, revision = cursor
