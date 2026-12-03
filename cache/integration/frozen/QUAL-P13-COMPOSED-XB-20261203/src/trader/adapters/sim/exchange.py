"""Actual deterministic VenueReads/Writes/Events adapter over VenueCore (P5 E10).

DispatchToken is checked, never issued here. No production permission or
readiness is inferred from this explicitly isolated virtual account.
"""

from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.adapters.sim.scripts import AFTER_EXECUTION, Fault, FaultKind, FaultScript
from trader.adapters.sim.settings import SimSettings
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import ApiTradingStatus, MarginType, PositionSide, WorkingType
from trader_domain.exec_ids import Ownership
from trader_domain.guard_wire import (
    FaultPhase,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    NotReadyReason,
    RefusalKind,
    SentAnswer,
    kind_of,
)
from trader_domain.outcomes import (
    HTTP_OK,
    ClassifiedOutcome,
    ClassifiedWriteOutcome,
    OutcomeClass,
    TransportPhase,
    classify_read_outcome,
    classify_write_outcome,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import BracketTable
from trader_domain.risk_money import LiquidationStatus
from trader_domain.user_events import (
    AccountBalanceUpdate,
    AccountEvent,
    AccountPositionUpdate,
    AlgoEvent,
    EventStamp,
    ListenKeyExpired,
    OrderEvent,
    StreamState,
    StreamStateCause,
    UserEvent,
)
from trader_domain.venue_core import (
    CoreAlgo,
    CoreFill,
    CoreOrder,
    CoreTrade,
    MarketFrame,
    VenueCore,
    VenueRefusal,
)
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

_ZERO: Final = Decimal(0)
_WORKING: Final = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
_SUM: Final = Context(prec=400)
_NOT_FOUND: Final = -2013
_INVALID: Final = -2010
# The venue answer of each scheduled venue-side fault: (HTTP status, native code, message),
# the same statuses and codes as the FakeBinance fault plan. A plain 503 "Service
# Unavailable." without a code is the retryable refusal; every answer is classified by E1.
_WIRE_ANSWERS: Final = MappingProxyType(
    {
        FaultKind.REFUSE_503: (503, None, "Service Unavailable."),
        FaultKind.REFUSE_1008: (503, -1008, "Request throttled by system-level protection."),
        FaultKind.REFUSE_1001: (500, -1001, "Internal error; unable to process your request."),
        FaultKind.RATE_429: (429, -1003, "Synthetic rate limit"),
        FaultKind.BAN_418: (418, -1003, "Synthetic auto-ban"),
        FaultKind.PERMISSION_FLIP: (401, -2015, "Permissions changed"),
        FaultKind.SYMBOL_RESTRICT: (400, -5024, "Symbol not trading"),
        FaultKind.CLOCK_SKEW: (400, -1021, "Timestamp outside recvWindow"),
        FaultKind.QUERY_LAG: (400, _NOT_FOUND, "Order does not exist"),
        FaultKind.HTTP_503_UNKNOWN: (
            503,
            -1000,
            "Unknown error, please check your request or try again later.",
        ),
        FaultKind.HTTP_408: (408, -1007, "Timeout waiting for response from backend server."),
        FaultKind.ERROR_1006: (500, -1006, "Unexpected response. Execution status unknown."),
        FaultKind.ERROR_1007: (
            500,
            -1007,
            "Timeout waiting for response from backend server. Execution status unknown.",
        ),
    }
)
_RETRY_AFTER: Final = frozenset({FaultKind.RATE_429, FaultKind.BAN_418})
# Faults answered before any byte reaches the venue: write.status stays NEVER_SENT.
_UNSENT: Final = frozenset(
    {
        FaultKind.GATE_REFUSED,
        FaultKind.GATE_DOWN,
        FaultKind.NOT_READY_CLOCK,
        FaultKind.CONNECT_FAIL,
    }
)


class SimWriteStatus(StrEnum):
    """The gate's write.status answer for one client id (P5 AMENDMENT 5)."""

    NEVER_SENT = "NEVER_SENT"
    SENT = "SENT"
    UNKNOWN = "UNKNOWN"


def _total(values: Iterable[Decimal]) -> Decimal:
    with localcontext(_SUM):
        return sum(values, _ZERO)


type WriteRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


@dataclass(frozen=True, slots=True)
class SimCall:
    operation: str
    dispatch_key: object
    client_id: str | None
    executed: bool
    outcome: OutcomeClass
    model_version: int = 1
    calibration: str = "UNCALIBRATED"


class SimExchange:
    """Explicit virtual clock, listing segment and independent capital allocations."""

    def __init__(self, settings: SimSettings, clock: ManualClock, faults: FaultScript) -> None:
        if (
            type(settings) is not SimSettings
            or type(clock) is not ManualClock
            or type(faults) is not FaultScript
        ):
            raise TypeError("Sim requires native settings, virtual clock and fault script")
        if type(clock.monotonic_ns()) is not int or clock.monotonic_ns() < 0:
            raise ValueError("virtual monotonic clock must start at native nonnegative nanoseconds")
        self.settings = SimSettings.model_validate(settings, strict=True)
        self.clock = clock
        self.faults = faults
        capital = {row.key: row for row in settings.capital}
        self.cores = {
            profile.key: VenueCore(
                profile,
                clock,
                wallet=capital[profile.key].wallet,
                isolated_collateral=capital[profile.key].isolated_collateral,
                leverage=capital[profile.key].leverage,
                closed_client_id_reusable=settings.closed_client_id_reusable,
            )
            for profile in settings.profiles
        }
        self.log: list[SimCall] = []
        self._events: deque[tuple[int, UserEvent]] = deque()
        self._seen_orders: dict[tuple[InstrumentKey, str], CoreOrder] = {}
        self._seen_algos: dict[tuple[InstrumentKey, str], CoreAlgo] = {}
        self._seen_fills: dict[InstrumentKey, int] = dict.fromkeys(self.cores, 0)
        # write.status: True once a write with this client id left for the venue.
        self._sent: dict[str, bool] = {}
        self._requests = 0

    @property
    def scope(self) -> VenueScope:
        return self.settings.scope

    def capabilities(self, key: InstrumentKey) -> VenueCapabilities:
        return self._core(key).profile.capabilities

    def _core(self, key: InstrumentKey) -> VenueCore:
        if type(key) is not InstrumentKey or key not in self.cores:
            raise ValueError("instrument is not explicitly configured")
        return self.cores[key]

    def _keys(self, key: InstrumentKey | None) -> tuple[InstrumentKey, ...]:
        return tuple(self.cores) if key is None else (self._core(key).profile.key,)

    def _step_before(self, utc_ns: int) -> None:
        """Match every order that becomes ready strictly before ``utc_ns`` at its own ready time.

        Section 8 walks the book at t + latency: an order ready before the next instant meets
        the book that is current then, never a later one.
        """
        while True:
            now = self.clock.now_utc_ns()
            pending = [
                row.ready_ns
                for core in self.cores.values()
                for row in core.orders.values()
                if row.status in _WORKING and now < row.ready_ns < utc_ns
            ]
            if not pending:
                return
            self.clock.advance_ns(min(pending) - now)
            for core in self.cores.values():
                core.advance()
                self._capture(core)

    def advance_to(self, utc_ns: int) -> None:
        if type(utc_ns) is not int or utc_ns < self.clock.now_utc_ns():
            raise ValueError("virtual time never moves backwards")
        self._step_before(utc_ns)
        self.clock.advance_ns(utc_ns - self.clock.now_utc_ns())
        for core in self.cores.values():
            core.advance()
            self._capture(core)

    def observe(
        self, key: InstrumentKey, frame: MarketFrame, *, book_sequence: int | None = None
    ) -> None:
        core = self._core(key)
        if type(frame) is not MarketFrame or frame.utc_ns < self.clock.now_utc_ns():
            raise ValueError("script observations have native nondecreasing virtual time")
        if core.frame is not None and frame.sequence <= core.frame.sequence:
            raise ValueError("script frame sequence must advance before changing virtual time")
        core.preflight_observation(frame, book_sequence=book_sequence)
        # Orders ready before the frame meet the book current at their ready time first; an
        # order ready exactly at the frame's instant meets the supplied current book.
        self._step_before(frame.utc_ns)
        self.clock.advance_ns(frame.utc_ns - self.clock.now_utc_ns())
        core.observe(frame, book_sequence=book_sequence)
        self._capture(core)

    def observe_trade(self, key: InstrumentKey, trade: CoreTrade, *, available_ns: int) -> None:
        """Apply the original print at its separately recorded availability instant."""
        core = self._core(key)
        if (
            type(available_ns) is not int
            or available_ns < self.clock.now_utc_ns()
            or available_ns < trade.event_utc_ns
        ):
            raise ValueError("recorded trade availability retains its actual clock domain")
        core.preflight_trade(trade)
        self._step_before(available_ns)
        self.clock.advance_ns(available_ns - self.clock.now_utc_ns())
        core.observe_trade(trade)
        self._capture(core)

    def inject_adl(
        self, key: InstrumentKey, quantity: Decimal, price: Decimal, commission: Decimal
    ) -> VenueOrder:
        core = self._core(key)
        row = core.delever(quantity, price, commission)
        self._capture(core)
        return self._order(core, row)

    def funding(
        self, key: InstrumentKey, transaction_id: str, rate: Decimal, *, utc_ns: int
    ) -> VenueIncome:
        core = self._core(key)
        events = self._events.copy()
        seen_orders = self._seen_orders.copy()
        seen_algos = self._seen_algos.copy()
        seen_fills = self._seen_fills.copy()
        with core.funding_transaction():
            committed = False
            try:
                income = core.funding(transaction_id, rate, utc_ns=utc_ns)
                result = VenueIncome(
                    scope=self.scope,
                    key=key,
                    transaction_id=transaction_id,
                    income_type=income.income_type,
                    asset=core.profile.margin_asset,
                    amount=income.amount,
                    event_time_ms=utc_ns // NS_PER_MS,
                )
                self._account(core, "FUNDING_FEE", income.amount, utc_ns)
                self._capture(core)
                committed = True
            finally:
                if not committed:
                    self._events.clear()
                    self._events.extend(events)
                    self._seen_orders.clear()
                    self._seen_orders.update(seen_orders)
                    self._seen_algos.clear()
                    self._seen_algos.update(seen_algos)
                    self._seen_fills.clear()
                    self._seen_fills.update(seen_fills)
            return result

    def _stamp(self, utc_ns: int | None) -> EventStamp:
        native_ms = None if utc_ns is None else utc_ns // NS_PER_MS
        return EventStamp(
            scope=self.scope,
            received_mono_ns=self.clock.monotonic_ns(),
            received_utc_ns=self.clock.now_utc_ns(),
            event_time_ms=native_ms,
            transaction_time_ms=native_ms,
        )

    def _emit(self, event: UserEvent, *, delay_ns: int = 0) -> None:
        self._events.append((self.clock.monotonic_ns() + delay_ns, event))

    def _order(self, core: VenueCore, row: CoreOrder) -> VenueOrder:
        req = row.request
        liq = row.ownership is Ownership.EXCHANGE_LIQUIDATION
        external = row.ownership is not Ownership.OWN
        return VenueOrder(
            scope=self.scope,
            key=req.key,
            family=core.profile.family,
            order_id=row.order_id,
            client_id=row.order_id if external else req.client_id,
            side=req.side,
            order_type=AlgoType.LIQUIDATION if liq else AlgoType(req.order_type.value),
            status=row.status,
            quantity=req.quantity,
            executed_quantity=row.executed_quantity,
            price=req.price,
            average_price=row.average_price(inverse=core.inverse),
            tif=req.tif,
            good_till_date_ms=req.good_till_date_ms,
            reduce_only=req.reduce_only,
            update_time_ms=row.updated_ns // NS_PER_MS,
            ownership=row.ownership,
        )

    def _algo(self, core: VenueCore, row: CoreAlgo) -> VenueAlgo:
        req = row.request
        return VenueAlgo(
            scope=self.scope,
            key=req.key,
            family=core.profile.family,
            algo_id=row.algo_id,
            client_id=req.client_id,
            child_order_id=row.child_order_id,
            side=req.side,
            algo_type=req.algo_type,
            status=row.status,
            quantity=req.quantity,
            trigger_price=req.trigger_price,
            limit_price=req.limit_price,
            tif=req.tif,
            good_till_date_ms=req.good_till_date_ms,
            working_type=WorkingType.MARK_PRICE,
            reduce_only=req.reduce_only,
            close_position=req.close_position,
            update_time_ms=row.updated_ns // NS_PER_MS,
            ownership=Ownership.OWN,
        )

    def _fill(self, core: VenueCore, row: CoreFill, index: int) -> VenueFill:
        req = core.orders[row.order_id].request
        return VenueFill(
            scope=self.scope,
            key=core.profile.key,
            trade_id=f"SIMF-{core.profile.key.text}-{index}",
            order_id=row.order_id,
            client_id=row.order_id if row.liquidation or row.adl else req.client_id,
            side=req.side,
            quantity=row.quantity,
            price=row.price,
            commission=row.commission,
            commission_asset=core.profile.commission_asset,
            realized_pnl=row.realized_pnl,
            event_time_ms=row.utc_ns // NS_PER_MS,
            ownership=Ownership.EXCHANGE_LIQUIDATION
            if row.liquidation
            else Ownership.EXCHANGE_ADL
            if row.adl
            else Ownership.OWN,
        )

    def _order_event(
        self, core: VenueCore, row: CoreOrder, fill: CoreFill | None, index: int | None
    ) -> OrderEvent:
        snap, req = self._order(core, row), row.request
        return OrderEvent(
            kind="ORDER_TRADE_UPDATE",
            key=req.key,
            stamp=self._stamp(row.updated_ns),
            order_id=row.order_id,
            client_id=snap.client_id,
            execution_type="TRADE" if fill is not None else row.status.value,
            status=row.status,
            exchange_status=row.status.value,
            original_quantity=req.quantity,
            last_quantity=None if fill is None else fill.quantity,
            cumulative_quantity=row.executed_quantity,
            last_price=None if fill is None else fill.price,
            order_price=req.price,
            average_price=row.average_price(inverse=core.inverse),
            trade_id=None if index is None else f"SIMF-{core.profile.key.text}-{index}",
            modification_id=None,
            order_trade_time_ms=row.updated_ns // NS_PER_MS,
            side=req.side,
            order_type=snap.order_type,
            tif=req.tif,
            position_side=PositionSide.BOTH,
            reduce_only=req.reduce_only,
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
            stp_raw=req.stp.value,
            price_match_raw=None,
            good_till_date_ms=req.good_till_date_ms,
            expiry_reason_raw=row.expiry_reason,
        )

    def _account(self, core: VenueCore, reason: str, change: Decimal, utc_ns: int) -> None:
        mark = None if core.frame is None else core.frame.mark_price
        self._emit(
            AccountEvent(
                kind="ACCOUNT_UPDATE",
                stamp=self._stamp(utc_ns),
                reason_raw=reason,
                balances=(
                    AccountBalanceUpdate(
                        asset=core.profile.margin_asset,
                        wallet_balance=_total(
                            row.wallet
                            for row in self.cores.values()
                            if row.profile.margin_asset == core.profile.margin_asset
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
                        unrealized_pnl=None if mark is None else core.unrealized(mark),
                        margin_type=MarginType.ISOLATED,
                        isolated_wallet=core.collateral,
                    ),
                ),
                funding_symbol=core.profile.key.symbol if reason == "FUNDING_FEE" else None,
            )
        )

    def _capture(self, core: VenueCore) -> None:
        key = core.profile.key
        new_fills = core.fills[self._seen_fills[key] :]
        indexes = {id(fill): index for index, fill in enumerate(core.fills, start=1)}
        for identity, row in core.orders.items():
            old = self._seen_orders.get((key, identity))
            if old == row:
                continue
            old_count = 0 if old is None else len(old.fills)
            if old is None and row.status is not OrderStatus.REJECTED:
                self._emit(
                    self._order_event(
                        core, replace(row, fills=(), status=OrderStatus.NEW), None, None
                    )
                )
            for count, fill in enumerate(row.fills[old_count:], start=old_count + 1):
                status = (
                    OrderStatus.FILLED
                    if count == len(row.fills) and row.executed_quantity == row.request.quantity
                    else OrderStatus.PARTIALLY_FILLED
                )
                partial = replace(
                    row, fills=row.fills[:count], status=status, updated_ns=fill.utc_ns
                )
                self._emit(self._order_event(core, partial, fill, indexes[id(fill)]))
            if (old is not None and old_count == len(row.fills)) or row.status in {
                OrderStatus.CANCELED,
                OrderStatus.REJECTED,
                OrderStatus.EXPIRED,
            }:
                self._emit(self._order_event(core, row, None, None))
            self._seen_orders[(key, identity)] = row
        for identity, algo in core.algos.items():
            if self._seen_algos.get((key, identity)) == algo:
                continue
            algo_req = algo.request
            self._emit(
                AlgoEvent(
                    kind="ALGO_UPDATE",
                    key=key,
                    stamp=self._stamp(algo.updated_ns),
                    algo_id=identity,
                    client_algo_id=algo_req.client_id,
                    status=algo.status,
                    exchange_status=algo.status.value,
                    rejection_reason_raw=None,
                    algo_type_raw=algo_req.algo_type.value,
                    order_type=algo_req.algo_type,
                    side=algo_req.side,
                    position_side=PositionSide.BOTH,
                    tif=algo_req.tif,
                    quantity=algo_req.quantity,
                    child_order_id=algo.child_order_id,
                    actual_average_price=None,
                    actual_quantity=None,
                    actual_order_type_raw=None,
                    trigger_price=algo_req.trigger_price,
                    order_price=algo_req.limit_price,
                    working_type=WorkingType.MARK_PRICE,
                    reduce_only=algo_req.reduce_only,
                    close_position=algo_req.close_position,
                    price_protect=algo_req.price_protect,
                    activated=algo.activated,
                    trigger_time_ms=None
                    if algo.child_order_id is None
                    else algo.updated_ns // NS_PER_MS,
                    good_till_date_ms=algo_req.good_till_date_ms,
                    stp_raw=algo_req.stp.value,
                    price_match_raw=None,
                )
            )
            self._seen_algos[(key, identity)] = algo
        if new_fills:
            self._account(
                core,
                "ORDER",
                _total(fill.realized_pnl - fill.commission for fill in new_fills),
                self.clock.now_utc_ns(),
            )
        self._seen_fills[key] = len(core.fills)

    def _deadline(self, deadline_ns: int) -> bool:
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ValueError("deadline is native nonnegative monotonic nanoseconds")
        return deadline_ns > self.clock.monotonic_ns()

    def _gate(
        self,
        kind: GateOutcomeKind,
        *,
        sent: SentAnswer | None = None,
        refusal: GateRefusal | None = None,
        not_ready: NotReadyReason | None = None,
        fault_phase: FaultPhase | None = None,
    ) -> ClassifiedWriteOutcome:
        """Classify one gate.write answer with E1 classify_write_outcome, never a local table."""
        self._requests += 1
        answer = GateOutcome(
            request_id=f"sim-{self._requests}",
            outcome=kind,
            sent=sent,
            refusal=refusal,
            not_ready=not_ready,
            fault_phase=fault_phase,
        )
        return classify_write_outcome(segment=self.scope.segment, gate_outcome=answer)

    def _venue_answer(self, status: int, code: int | None, message: str) -> ClassifiedWriteOutcome:
        body: dict[str, object] = {} if code is None else {"code": code}
        if status != HTTP_OK:
            body["msg"] = message
        sent = SentAnswer(
            status=status,
            rate_headers={},
            body=canonical_bytes(body).decode("ascii"),
            sign_ts=self.clock.now_utc_ns() // NS_PER_MS,
        )
        return self._gate(GateOutcomeKind.SENT, sent=sent)

    def _write_fault(self, fault: Fault) -> ClassifiedWriteOutcome:
        """AMEND5 gate fault switches and RC9.1 venue faults, each through E1."""
        kind = fault.kind
        if kind is FaultKind.GATE_REFUSED and fault.guard_code is not None:
            refusal_kind = kind_of(fault.guard_code)
            return self._gate(
                GateOutcomeKind.REFUSED,
                refusal=GateRefusal(
                    code=fault.guard_code,
                    kind=refusal_kind,
                    retry_after_ms=fault.value if refusal_kind is RefusalKind.RACE else None,
                ),
            )
        if kind is FaultKind.NOT_READY_CLOCK:
            return self._gate(GateOutcomeKind.NOT_READY, not_ready=NotReadyReason.CLOCK)
        phase = {
            FaultKind.CONNECT_FAIL: FaultPhase.CONNECT,
            FaultKind.WRITE_UNKNOWN: FaultPhase.WRITE,
            FaultKind.DROP_RESPONSE: FaultPhase.READ,
        }.get(kind)
        if phase is not None:
            return self._gate(GateOutcomeKind.FAULT, fault_phase=phase)
        if kind is FaultKind.GATE_DOWN:
            # sbox.sock unavailable before a frame was written: provably NOT_SENT (AMEND5).
            return replace(
                classify_write_outcome(segment=self.scope.segment, local_refused=True),
                reason_code=RiskCode.GATE_DOWN,
            )
        status, code, message = _WIRE_ANSWERS[kind]
        outcome = self._venue_answer(status, code, message)
        if kind in _RETRY_AFTER:
            # The layer that reads the headers carries Retry-After as seconds (BX-RL-03).
            outcome = replace(outcome, retry_after_s=fault.value)
        return outcome

    def _read_fault(self, fault: Fault) -> ClassifiedOutcome:
        kind = fault.kind
        if kind in {FaultKind.GATE_REFUSED, FaultKind.GATE_DOWN, FaultKind.NOT_READY_CLOCK}:
            return ClassifiedOutcome(OutcomeClass.NOT_SENT, f"sim:{kind.value}")
        phase = {
            FaultKind.CONNECT_FAIL: TransportPhase.CONNECT,
            FaultKind.WRITE_UNKNOWN: TransportPhase.WRITE,
            FaultKind.DROP_RESPONSE: TransportPhase.READ,
        }.get(kind)
        if phase is not None:
            return classify_read_outcome(fault_phase=phase)
        status, code, message = _WIRE_ANSWERS[kind]
        outcome = classify_read_outcome(http_status=status, exchange_code=code, message=message)
        if kind in _RETRY_AFTER:
            outcome = replace(outcome, retry_after_s=fault.value)
        return outcome

    def _read[T](self, operation: str, deadline_ns: int, fetch: Callable[[], T]) -> VenueResult[T]:
        if not self._deadline(deadline_ns):
            return VenueResult(ClassifiedOutcome(OutcomeClass.NOT_SENT, "sim:deadline"), None)
        fault = self.faults.take(operation)
        if fault is not None:
            return VenueResult(self._read_fault(fault), None)
        try:
            snapshot = fetch()
        except KeyError:
            # Binance -2013 "Order does not exist": E1 STATE_CONFLICT, the only form the E2
            # absence rule and the E3 recon rule accept as a not-found observation.
            return VenueResult(
                classify_read_outcome(http_status=400, exchange_code=_NOT_FOUND), None
            )
        return VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, "sim:read"), snapshot)

    def write_status(self, client_id: str) -> SimWriteStatus:
        """The gate's write.status for ``client_id``: SENT once any write with it left for the
        venue, NEVER_SENT otherwise; a scheduled WRITE_UNKNOWN fault answers UNKNOWN."""
        if type(client_id) is not str or not client_id:
            raise ValueError("write.status names one native client id")
        if self.faults.take("write_status") is not None:
            return SimWriteStatus.UNKNOWN
        return (
            SimWriteStatus.SENT if self._sent.get(client_id, False) else SimWriteStatus.NEVER_SENT
        )

    def _write[T](
        self,
        operation: str,
        token: DispatchToken,
        request: WriteRequest,
        deadline_ns: int,
        action: Callable[[VenueCore], T],
    ) -> VenueResult[T]:
        expected: type[object] = {
            "submit_order": OrderRequest,
            "submit_algo": AlgoRequest,
            "cancel_order": CancelRequest,
            "cancel_algo": CancelRequest,
            "amend_order": AmendRequest,
            "set_leverage": SettingRequest,
            "set_margin_type": SettingRequest,
        }[operation]
        if type(request) is not expected:
            raise TypeError("operation requires its exact native request model")
        request = request.model_validate(request, strict=True)
        if (
            type(token) is not DispatchToken
            or token.key != request.dispatch_key
            or request.scope != self.scope
        ):
            raise ValueError("write needs its matching dispatcher token and exact Sim scope")
        core = self._core(request.key)
        client_id: str | None = getattr(request, "client_id", None)
        placed = client_id if operation in {"submit_order", "submit_algo"} else None
        fault = self.faults.take(operation)
        outcome: ClassifiedWriteOutcome | None = None
        if not self._deadline(deadline_ns) or core.frame is None:
            # Refused locally before any byte left: provably NOT_SENT.
            outcome = replace(
                classify_write_outcome(segment=self.scope.segment, local_refused=True),
                rule="sim:deadline" if core.frame is not None else "sim:no_market_observation",
            )
            self._record_sent(placed, sent=False)
        elif (
            fault is not None
            and fault.kind not in AFTER_EXECUTION
            and fault.kind is not FaultKind.ALGO_REJECT
        ):
            outcome = self._write_fault(fault)
            self._record_sent(placed, sent=fault.kind not in _UNSENT)
        if outcome is not None:
            return self._unexecuted(operation, request, client_id, outcome)
        self._record_sent(placed, sent=True)
        try:
            snapshot = action(core)
            if fault is not None and fault.kind is FaultKind.ALGO_REJECT:
                # FakeBinance ALGO_REJECT: the conditional is accepted and REJECTED at trigger.
                if not isinstance(snapshot, VenueAlgo):
                    raise TypeError("ALGO_REJECT belongs only to a conditional submission")
                core.refuse_when_triggered(snapshot.algo_id)
        except VenueRefusal as refusal:
            answer = self._venue_answer(400, refusal.code, str(refusal))
            return self._unexecuted(operation, request, client_id, answer)
        except (ValueError, KeyError):
            answer = self._venue_answer(400, _INVALID, "sim:invalid_request_or_state")
            return self._unexecuted(operation, request, client_id, answer)
        self._capture(core)
        rejection = (
            core.orders[snapshot.order_id].rejection_code
            if isinstance(snapshot, VenueOrder) and snapshot.status is OrderStatus.REJECTED
            else None
        )
        outcome = (
            self._venue_answer(HTTP_OK, None, "")
            if rejection is None
            else self._venue_answer(400, rejection, "sim:matching_refusal")
        )
        self.log.append(
            SimCall(
                operation,
                request.dispatch_key,
                client_id,
                outcome.data_trustworthy,
                outcome.outcome_class,
            )
        )
        if fault is not None and fault.kind in AFTER_EXECUTION:
            return VenueResult(self._write_fault(fault), None)
        return VenueResult(outcome, snapshot if outcome.data_trustworthy else None)

    def _unexecuted[T](
        self,
        operation: str,
        request: WriteRequest,
        client_id: str | None,
        outcome: ClassifiedWriteOutcome,
    ) -> VenueResult[T]:
        self.log.append(
            SimCall(
                operation,
                request.dispatch_key,
                client_id,
                executed=False,
                outcome=outcome.outcome_class,
            )
        )
        return VenueResult(outcome, None)

    def _record_sent(self, client_id: str | None, *, sent: bool) -> None:
        if client_id is not None:
            self._sent[client_id] = self._sent.get(client_id, False) or sent

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return self._write(
            "submit_order",
            token,
            request,
            deadline_ns,
            lambda core: self._order(core, core.accept(request)),
        )

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return self._write(
            "submit_algo",
            token,
            request,
            deadline_ns,
            lambda core: self._algo(core, core.conditional(request)),
        )

    @staticmethod
    def _client_id(row: CoreOrder | CoreAlgo) -> str:
        """The client id the venue reports: an exchange liquidation/ADL row answers only to its
        own native id, never to the own client id of the order its typed template came from."""
        if isinstance(row, CoreOrder) and row.ownership is not Ownership.OWN:
            return row.order_id
        return row.request.client_id

    def _target(
        self, core: VenueCore, client_id: str | None, order_id: str | None, *, algo: bool
    ) -> str:
        # A reused client id targets its latest row (FakeBinance _find_order).
        rows: dict[str, CoreOrder] | dict[str, CoreAlgo] = core.algos if algo else core.orders
        matches = [
            identity
            for identity, row in rows.items()
            if (client_id is None or self._client_id(row) == client_id)
            and (order_id is None or identity == order_id)
        ]
        if not matches:
            raise VenueRefusal(_NOT_FOUND, "the target does not exist")
        return matches[-1]

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        def action(core: VenueCore) -> VenueOrder:
            if request.store is not OrderStore.ORDER:
                raise ValueError("normal cancel cannot target the conditional store")
            identity = self._target(core, request.client_id, request.venue_order_id, algo=False)
            if core.orders[identity].status not in _WORKING:
                # Binance -2011 "Unknown order sent": a terminal order is never re-cancelled.
                raise VenueRefusal(-2011, "only a working order can be cancelled")
            return self._order(core, core.cancel(identity))

        return self._write("cancel_order", token, request, deadline_ns, action)

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        def action(core: VenueCore) -> VenueAlgo:
            if request.store is not OrderStore.ALGO:
                raise ValueError("conditional cancel cannot target the normal store")
            identity = self._target(core, request.client_id, request.venue_order_id, algo=True)
            if core.algos[identity].status is not AlgoStatus.NEW:
                raise VenueRefusal(-2011, "only a working conditional can be cancelled")
            return self._algo(core, core.cancel_conditional(identity))

        return self._write("cancel_algo", token, request, deadline_ns, action)

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        def action(core: VenueCore) -> VenueOrder:
            if not core.profile.capabilities.amend:
                raise ValueError("amend is not supported by this supplied profile")
            return self._order(
                core,
                core.revise(
                    self._target(core, request.client_id, request.venue_order_id, algo=False),
                    quantity=request.quantity,
                    price=request.price,
                ),
            )

        return self._write("amend_order", token, request, deadline_ns, action)

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        def action(core: VenueCore) -> VenueConfig:
            leverage = request.leverage
            if leverage is None or request.margin_type is not None:
                raise ValueError("leverage operation needs explicit leverage")
            if core.quantity or any(row.status in _WORKING for row in core.orders.values()):
                raise ValueError("synthetic leverage changes require no position or working order")
            if leverage > core.profile.brackets.tiers[0].max_leverage:
                raise ValueError("leverage exceeds the supplied bracket")
            core.leverage = leverage
            return self._config(ConfigKind.SYMBOL_CONFIG, core)

        return self._write("set_leverage", token, request, deadline_ns, action)

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        def action(core: VenueCore) -> VenueConfig:
            if request.margin_type is not MarginType.ISOLATED or request.leverage is not None:
                raise ValueError("this synthetic model supports only isolated margin")
            return self._config(ConfigKind.SYMBOL_CONFIG, core)

        return self._write("set_margin_type", token, request, deadline_ns, action)

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        def fetch() -> VenueOrder:
            core = self._core(key)
            row = next(
                (
                    row
                    for row in reversed(tuple(core.orders.values()))
                    if self._client_id(row) == client_id
                ),
                None,
            )
            if row is None:
                raise KeyError(client_id)
            return self._order(core, row)

        return self._read("order_by_client_id", deadline_ns, fetch)

    async def algo_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        def fetch() -> VenueAlgo:
            core = self._core(key)
            row = next(
                (
                    row
                    for row in reversed(tuple(core.algos.values()))
                    if row.request.client_id == client_id
                ),
                None,
            )
            if row is None:
                raise KeyError(client_id)
            return self._algo(core, row)

        return self._read("algo_by_client_id", deadline_ns, fetch)

    async def working_orders(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        return self._read(
            "working_orders",
            deadline_ns,
            lambda: tuple(
                self._order(self.cores[k], row)
                for k in self._keys(key)
                for row in self.cores[k].orders.values()
                if row.status in _WORKING
            ),
        )

    async def working_algos(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        return self._read(
            "working_algos",
            deadline_ns,
            lambda: tuple(
                self._algo(self.cores[k], row)
                for k in self._keys(key)
                for row in self.cores[k].algos.values()
                if row.status is AlgoStatus.NEW
            ),
        )

    def _position(self, core: VenueCore) -> tuple[VenuePosition, LiquidationStatus | None]:
        mark = None if core.frame is None else core.frame.mark_price
        liquidation_status, liquidation_price = core.liquidation_result()
        position = VenuePosition(
            scope=self.scope,
            key=core.profile.key,
            family=core.profile.family,
            signed_quantity=core.quantity,
            qty_unit=core.profile.qty_unit,
            entry_price=core.entry_price,
            mark_price=mark,
            liquidation_price=liquidation_price,
            leverage=core.leverage,
            margin_type=MarginType.ISOLATED,
            margin_asset=core.profile.margin_asset,
            unrealized_pnl=None if mark is None else core.unrealized(mark),
            update_time_ms=self.clock.now_utc_ns() // NS_PER_MS,
        )
        return position, liquidation_status

    async def positions(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[tuple[VenuePosition, ...]]:
        liquidation_status: LiquidationStatus | None = None

        def fetch() -> tuple[VenuePosition, ...]:
            nonlocal liquidation_status
            positions = tuple(self._position(self.cores[k]) for k in self._keys(key))
            if key is not None and len(positions) == 1:
                liquidation_status = positions[0][1]
            return tuple(position for position, _status in positions)

        result = self._read("positions", deadline_ns, fetch)
        return replace(result, liquidation_status=liquidation_status)

    async def balances(self, *, deadline_ns: int) -> VenueResult[tuple[VenueBalance, ...]]:
        def fetch() -> tuple[VenueBalance, ...]:
            by_asset: dict[str, list[VenueCore]] = {}
            for core in self.cores.values():
                by_asset.setdefault(core.profile.margin_asset, []).append(core)
            return tuple(
                VenueBalance(
                    scope=self.scope,
                    asset=asset,
                    wallet_balance=_total(core.wallet for core in cores),
                    available_balance=None,
                    unrealized_pnl=None
                    if any(core.frame is None for core in cores)
                    else _total(
                        core.unrealized(core.frame.mark_price)
                        for core in cores
                        if core.frame is not None
                    ),
                    update_time_ms=self.clock.now_utc_ns() // NS_PER_MS,
                )
                for asset, cores in sorted(by_asset.items())
            )

        return self._read("balances", deadline_ns, fetch)

    @staticmethod
    def _window(since_ms: int, until_ms: int | None) -> None:
        if (
            type(since_ms) is not int
            or since_ms < 0
            or (until_ms is not None and (type(until_ms) is not int or until_ms < since_ms))
        ):
            raise ValueError("history requires native ordered millisecond bounds")

    async def fills_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        self._window(since_ms, until_ms)
        core = self._core(key)
        return self._read(
            "fills_since",
            deadline_ns,
            lambda: tuple(
                self._fill(core, row, index)
                for index, row in enumerate(core.fills, start=1)
                if since_ms <= row.utc_ns // NS_PER_MS
                and (until_ms is None or row.utc_ns // NS_PER_MS <= until_ms)
            ),
        )

    async def orders_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        self._window(since_ms, until_ms)
        core = self._core(key)
        return self._read(
            "orders_since",
            deadline_ns,
            lambda: tuple(
                self._order(core, row)
                for row in core.orders.values()
                if since_ms <= row.updated_ns // NS_PER_MS
                and (until_ms is None or row.updated_ns // NS_PER_MS <= until_ms)
            ),
        )

    async def algos_since(
        self, key: InstrumentKey, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        self._window(since_ms, until_ms)
        core = self._core(key)
        return self._read(
            "algos_since",
            deadline_ns,
            lambda: tuple(
                self._algo(core, row)
                for row in core.algos.values()
                if since_ms <= row.updated_ns // NS_PER_MS
                and (until_ms is None or row.updated_ns // NS_PER_MS <= until_ms)
            ),
        )

    async def liquidations_since(
        self, key: InstrumentKey | None, since_ms: int, *, until_ms: int | None, deadline_ns: int
    ) -> VenueResult[tuple[VenueFill, ...]]:
        self._window(since_ms, until_ms)
        return self._read(
            "liquidations_since",
            deadline_ns,
            lambda: tuple(
                self._fill(self.cores[k], row, index)
                for k in self._keys(key)
                for index, row in enumerate(self.cores[k].fills, start=1)
                if row.liquidation
                and since_ms <= row.utc_ns // NS_PER_MS
                and (until_ms is None or row.utc_ns // NS_PER_MS <= until_ms)
            ),
        )

    async def income_window(
        self, start_ms: int, end_ms: int, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueIncome, ...]]:
        self._window(start_ms, end_ms)
        return self._read(
            "income_window",
            deadline_ns,
            lambda: tuple(
                VenueIncome(
                    scope=self.scope,
                    key=key,
                    transaction_id=row.transaction_id,
                    income_type=row.income_type,
                    asset=core.profile.margin_asset,
                    amount=row.amount,
                    event_time_ms=row.utc_ns // NS_PER_MS,
                )
                for key, core in self.cores.items()
                for row in core.income
                if start_ms <= row.utc_ns // NS_PER_MS <= end_ms
            ),
        )

    def _config(self, kind: ConfigKind, core: VenueCore | None) -> VenueConfig:
        symbol = kind is ConfigKind.SYMBOL_CONFIG
        return VenueConfig(
            scope=self.scope,
            kind=kind,
            key=None if core is None else core.profile.key,
            leverage=core.leverage if symbol and core is not None else None,
            margin_type=MarginType.ISOLATED if symbol else None,
            dual_side_position=self.settings.dual_side_position
            if kind in {ConfigKind.ACCOUNT_CONFIG, ConfigKind.POSITION_MODE}
            else None,
            multi_assets_margin=self.settings.multi_assets_margin
            if kind in {ConfigKind.ACCOUNT_CONFIG, ConfigKind.ASSET_MODE}
            else None,
            trading_status=ApiTradingStatus(
                indicators=(), update_time_ms=None, as_of_utc_ns=self.clock.now_utc_ns()
            )
            if kind is ConfigKind.TRADING_STATUS
            else None,
            brackets=None,
            maker_commission=core.profile.maker_fee
            if kind is ConfigKind.COMMISSION and core is not None
            else None,
            taker_commission=core.profile.taker_fee
            if kind is ConfigKind.COMMISSION and core is not None
            else None,
        )

    async def symbol_config(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return self._read(
            "symbol_config",
            deadline_ns,
            lambda: self._config(ConfigKind.SYMBOL_CONFIG, self._core(key)),
        )

    async def account_config(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return self._read(
            "account_config", deadline_ns, lambda: self._config(ConfigKind.ACCOUNT_CONFIG, None)
        )

    async def position_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return self._read(
            "position_mode", deadline_ns, lambda: self._config(ConfigKind.POSITION_MODE, None)
        )

    async def asset_mode(self, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return self._read(
            "asset_mode", deadline_ns, lambda: self._config(ConfigKind.ASSET_MODE, None)
        )

    async def trading_status(
        self, key: InstrumentKey | None, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return self._read(
            "trading_status",
            deadline_ns,
            lambda: self._config(
                ConfigKind.TRADING_STATUS, None if key is None else self._core(key)
            ),
        )

    async def brackets(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[BracketTable]:
        return self._read("brackets", deadline_ns, lambda: self._core(key).profile.brackets)

    async def commission(self, key: InstrumentKey, *, deadline_ns: int) -> VenueResult[VenueConfig]:
        return self._read(
            "commission", deadline_ns, lambda: self._config(ConfigKind.COMMISSION, self._core(key))
        )

    def _ready_events(self) -> list[UserEvent]:
        ready: list[UserEvent] = []
        future: deque[tuple[int, UserEvent]] = deque()
        while self._events:
            due, event = self._events.popleft()
            if due <= self.clock.monotonic_ns():
                ready.append(event)
            else:
                future.append((due, event))
        self._events = future
        return ready

    async def events(self) -> AsyncIterator[UserEvent]:
        """Drain scheduled virtual observations; no host clock, sleeping or polling."""
        fault = self.faults.take("events")
        if fault is not None and fault.kind in {
            FaultKind.LISTENKEY_EXPIRE,
            FaultKind.DISCONNECT_24H,
        }:
            if fault.kind is FaultKind.LISTENKEY_EXPIRE:
                yield ListenKeyExpired(
                    kind="listenKeyExpired", stamp=self._stamp(self.clock.now_utc_ns())
                )
            else:
                yield StreamState(
                    kind="STREAM_STATE",
                    stamp=self._stamp(None),
                    connected=False,
                    cause=StreamStateCause.DISCONNECTED,
                    fault_reason=None,
                    close_info=None,
                )
            return
        ready = self._ready_events()
        if fault is not None:
            if fault.kind is FaultKind.STREAM_DROP:
                return
            if fault.kind is FaultKind.STREAM_REORDER:
                ready.reverse()
            elif fault.kind is FaultKind.STREAM_DUP:
                ready = [event for event in ready for _ in range(2)]
            elif fault.kind is FaultKind.STREAM_DELAY:
                for event in ready:
                    self._emit(event, delay_ns=fault.value)
                return
        for event in ready:
            yield event
