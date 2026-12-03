"""Pure deterministic fill, isolated margin and funding model (P5 E10, section8).

The caller supplies the clock, full profile and market observations. Every record
is versioned UNCALIBRATED. No network, database, signing, token issuance, random
fill probability or host clock is involved. The liquidation model is explicitly
an isolated SYNTHETIC_PAPER approximation, not an exchange risk engine.
"""

from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from typing import Annotated, Final, Literal, Self

from pydantic import Field

from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    AlgoStatus,
    OrderStatus,
    Side,
    TimeInForce,
)
from trader_domain.exec_ids import DispatchKey, Ownership
from trader_domain.market_models import MAX_INT64
from trader_domain.paper_money import paper_decimal_text
from trader_domain.paper_native_flat import NativePaperAllocation, pristine_native_allocation
from trader_domain.paper_queue import (
    MakerQueue,
    QueueOrder,
    QueueProfile,
    QueueReason,
    apply_book,
    apply_trade,
    start_queue,
)
from trader_domain.risk_inputs import BracketBasis
from trader_domain.risk_intent import OrderKind, RiskBook, WorkingType
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_funding_source import (
    CoreFundingAppliedCut,
    CoreFundingExposure,
    CoreFundingSettlement,
    CoreFundingSource,
    FundingSourceUnavailableError,
    booked_funding_source,
    funding_coverage_contains,
)
from trader_domain.venue_models import AlgoRequest, AlgoType, CapabilityStatus, OrderRequest
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_FM2_MODEL_VERSION: Final = 2
# Engineering precision covers the native 40 coefficient digits/30 adjusted exponent;
# arithmetic always runs in this local context, independent of the ambient one.
_MATH: Final = Context(prec=400)
_ACTIVE: Final = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
LiquidationReason = Literal["SYNTHETIC_COMPUTED_BOUNDARY", "SYNTHETIC_FUNDING_BANKRUPTCY"]
LiquidationPriceSource = Literal["COMPUTED_BOUNDARY", "INJECTED_OBSERVED_MARK"]


def _money(value: Decimal, *, positive: bool = False) -> None:
    if type(value) is not Decimal or not value.is_finite() or (positive and value <= 0):
        raise ValueError("a finite native Decimal is required")
    if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS or (
        value and abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("financial input exceeds native supported range")


def _gap_flag(value: object, book: RiskBook) -> None:
    if type(value) is not bool or (value and book is not RiskBook.PAPER):
        raise ValueError("native PAPER outage provenance required")


def _time(value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("time is native nonnegative integer nanoseconds")


def _trade_aggressor(value: object) -> None:
    if type(value) is not Side:
        raise TypeError("trade aggressor must be the native side")
    if value not in {Side.BUY, Side.SELL}:
        raise ValueError("original trade sequence and known aggressor side required")


def _fill_audit_model(profile: object, reason: object, trade_sequence: int | None) -> None:
    if type(profile) is not str or profile not in {"BASE", "STRESS"}:
        raise ValueError("native FM2 fill audit profile required")
    if reason is not None and (
        type(reason) is not str or reason not in {"QUEUE_FILL", "TRADE_THROUGH"}
    ):
        raise ValueError("native FM2 fill audit reason required")
    if (reason is None) != (trade_sequence is None):
        raise ValueError("native FM2 fill audit trade/reason linkage required")


class VenueRefusal(ValueError):  # noqa: N818 - a venue answer, kept a ValueError for callers
    """A refusal that carries the native venue code a real exchange gives for it.

    -4116 a client id still in use, -2011 a target that is no longer working, -5025 an amend
    of a non-LIMIT order, -5027 an amend that changes nothing. It stays a ValueError so every
    existing caller that treats a refused request as a local refusal keeps working.
    """

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class LiquidityLevel:
    price: Decimal
    quantity: Decimal

    def __post_init__(self) -> None:
        _money(self.price, positive=True)
        _money(self.quantity, positive=True)


@dataclass(frozen=True, slots=True)
class MarketFrame:
    sequence: int
    utc_ns: int
    mark_price: Decimal
    contract_price: Decimal
    bids: tuple[LiquidityLevel, ...]
    asks: tuple[LiquidityLevel, ...]

    def __post_init__(self) -> None:
        _time(self.sequence)
        _time(self.utc_ns)
        _money(self.mark_price, positive=True)
        _money(self.contract_price, positive=True)
        for side, reverse in ((self.bids, True), (self.asks, False)):
            if type(side) is not tuple or any(type(row) is not LiquidityLevel for row in side):
                raise TypeError("book sides are immutable native liquidity levels")
            prices = tuple(row.price for row in side)
            if prices != tuple(sorted(set(prices), reverse=reverse)):
                raise ValueError("book levels are unique and correctly ordered")
        if self.bids and self.asks and self.bids[0].price >= self.asks[0].price:
            raise ValueError("a book must not be crossed or locked")


def _absent_mark(value: object) -> bool:
    return value is None


@dataclass(frozen=True, slots=True)
class CoreExecutionTimes:
    """Original print UTC domains, retained passively alongside a model2 fill.

    Event and availability are supplied by the actual source producer; posting
    is the original Core clock at booking. None on the containing fill means
    these facts were not supplied, not that one domain equals another.
    """

    event_utc_ns: int
    available_utc_ns: int
    posted_utc_ns: int

    def __post_init__(self) -> None:
        for value in (self.event_utc_ns, self.available_utc_ns, self.posted_utc_ns):
            _time(value)


@dataclass(frozen=True, slots=True)
class CoreFill:
    order_id: str
    quantity: Decimal
    price: Decimal
    maker: bool
    commission: Decimal
    realized_pnl: Decimal
    utc_ns: int
    liquidation: bool
    adl: bool = False
    model_version: Literal[1, 2] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"

    liquidation_reason: LiquidationReason | None = None
    liquidation_price_source: LiquidationPriceSource | None = None
    gap_replay: bool = False
    mark_state: Annotated["CoreMarkState | None", Field(exclude_if=_absent_mark)] = None
    execution_times: Annotated[CoreExecutionTimes | None, Field(exclude_if=_absent_mark)] = None


@dataclass(frozen=True, slots=True)
class CoreOrder:
    order_id: str
    request: OrderRequest
    status: OrderStatus
    fills: tuple[CoreFill, ...]
    ready_ns: int
    updated_ns: int
    resting: bool
    expiry_reason: str | None
    rejection_code: int | None
    ownership: Ownership = Ownership.OWN
    model_version: Literal[1, 2] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"

    @property
    def executed_quantity(self) -> Decimal:
        with localcontext(_MATH):
            return sum((row.quantity for row in self.fills), _ZERO)

    def average_price(self, *, inverse: bool) -> Decimal | None:
        if not self.fills:
            return None
        with localcontext(_MATH):
            quantity = self.executed_quantity
            if inverse:
                return quantity / sum((row.quantity / row.price for row in self.fills), _ZERO)
            return sum((row.quantity * row.price for row in self.fills), _ZERO) / quantity


@dataclass(frozen=True, slots=True)
class CoreAlgo:
    algo_id: str
    request: AlgoRequest
    status: AlgoStatus
    child_order_id: str | None
    extreme: Decimal | None
    activated: bool
    updated_ns: int
    model_version: Literal[1, 2] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"


@dataclass(frozen=True, slots=True)
class CoreIncome:
    transaction_id: str
    amount: Decimal
    utc_ns: int
    income_type: str
    model_version: Literal[1, 2] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"
    mark_state: Annotated["CoreMarkState | None", Field(exclude_if=_absent_mark)] = None
    fill_count_at_income: Annotated[int | None, Field(exclude_if=_absent_mark)] = None
    funding_settlement: Annotated[CoreFundingSettlement | None, Field(exclude_if=_absent_mark)] = (
        None
    )


@dataclass(frozen=True, slots=True)
class CoreTrade:
    """Original admitted print facts; event time stays in the exchange UTC domain.

    The adapter supplies the actual producer reference and admits its original
    receipt/clock/continuity. This is engine input DATA, not a stream authority.
    """

    sequence: int
    event_utc_ns: int
    price: Decimal
    quantity: Decimal
    aggressor: Side
    source_event_ref: str
    available_utc_ns: Annotated[int | None, Field(exclude_if=_absent_mark)] = None

    def __post_init__(self) -> None:
        _time(self.sequence)
        _time(self.event_utc_ns)
        if self.available_utc_ns is not None:
            _time(self.available_utc_ns)
        _money(self.price, positive=True)
        _money(self.quantity, positive=True)
        if self.sequence > MAX_INT64:
            raise ValueError("original trade sequence and known aggressor side required")
        _trade_aggressor(self.aggressor)
        if type(self.source_event_ref) is not str or not self.source_event_ref:
            raise ValueError("original trade event reference required")


@dataclass(frozen=True, slots=True)
class CoreMakerQueue:
    order_id: str
    state: MakerQueue

    def __post_init__(self) -> None:
        if (
            type(self.order_id) is not str
            or not self.order_id
            or type(self.state) is not MakerQueue
        ):
            raise ValueError("native queue order identity and state required")


@dataclass(frozen=True, slots=True)
class CoreFillAudit:
    """Native fill facts retained with the original CoreSnapshot, never a lab job."""

    order_id: str
    fill_index: int
    profile: QueueProfile
    source_event_ref: str
    book_sequence: int
    trade_sequence: int | None
    price: Decimal
    quantity: Decimal
    ahead_before: Decimal
    ahead_after: Decimal
    reason: QueueReason | None
    utc_ns: int
    execution_times: Annotated[CoreExecutionTimes | None, Field(exclude_if=_absent_mark)] = None

    def __post_init__(self) -> None:
        for value in (self.fill_index, self.book_sequence, self.utc_ns):
            _time(value)
        if self.trade_sequence is not None:
            _time(self.trade_sequence)
        _fill_audit_model(self.profile, self.reason, self.trade_sequence)
        if (
            type(self.order_id) is not str
            or not self.order_id
            or type(self.source_event_ref) is not str
            or not self.source_event_ref
        ):
            raise ValueError("native FM2 fill audit provenance required")
        for amount in (self.price, self.quantity, self.ahead_before, self.ahead_after):
            paper_decimal_text(amount)
        if self.price <= 0 or self.quantity <= 0 or min(self.ahead_before, self.ahead_after) < 0:
            raise ValueError("native FM2 fill audit quantities are outside their domain")


@dataclass(frozen=True, slots=True)
class CoreMatchedFill:
    """One original T0/T1 match, with its original model and time facts.

    Prices already include the matcher's modeled adverse terms. No price,
    latency, measured availability or missing observation is inferred here.
    """

    match_ref: str
    source_event_ref: str
    key: InstrumentKey
    side: Side
    dispatch_key: DispatchKey
    decision_ns: int
    arrival_ns: int
    match_ns: int
    price: Decimal
    quantity: Decimal
    maker: bool
    final: bool
    decision_price: Decimal | None
    arrival_price: Decimal
    latency_model_version: str
    latency_source: str
    cost_model_version: str
    latency_sample_ref: str | None = None
    paired_result_ref: str | None = None
    base_price: Decimal | None = None
    stress_price: Decimal | None = None
    labels: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _matched_instrument(self.key)
        _matched_dispatch(self.dispatch_key)
        _trade_aggressor(self.side)
        for stamp in (self.decision_ns, self.arrival_ns, self.match_ns):
            _time(stamp)
        if not self.decision_ns <= self.arrival_ns <= self.match_ns:
            raise ValueError("original matched decision/arrival/fill chronology required")
        for amount in (self.price, self.quantity, self.arrival_price):
            _money(amount, positive=True)
        for optional_amount in (self.decision_price, self.base_price, self.stress_price):
            if optional_amount is not None:
                _money(optional_amount, positive=True)
        _matched_flags(self.maker, self.final)
        _matched_refs(
            self.match_ref,
            self.source_event_ref,
            self.latency_model_version,
            self.latency_source,
            self.cost_model_version,
        )
        for ref in (self.latency_sample_ref, self.paired_result_ref):
            if ref is not None:
                _matched_refs(ref)
        if type(self.labels) is not tuple:
            raise TypeError("original matched labels must be immutable")
        _matched_refs(*self.labels)


def _matched_instrument(value: object) -> None:
    if type(value) is not InstrumentKey:
        raise TypeError("original native matched instrument required")


def _matched_dispatch(value: object) -> None:
    if type(value) is not DispatchKey:
        raise TypeError("original native matched dispatch identity required")


def _matched_flags(*values: object) -> None:
    if any(type(value) is not bool for value in values):
        raise ValueError("native matched maker/final flags required")


def _matched_refs(*values: object) -> None:
    if any(type(value) is not str or not value for value in values):
        raise ValueError("original nonempty matched reference facts required")


def _matched_end_status(value: object) -> None:
    if type(value) is not OrderStatus or value not in {OrderStatus.EXPIRED, OrderStatus.REJECTED}:
        raise ValueError("original expired or rejected outcome required")


@dataclass(frozen=True, slots=True)
class CoreMatchedEnd:
    """Original terminal T0/T1 outcome, including an order with no fills."""

    end_ref: str
    source_event_ref: str
    key: InstrumentKey
    side: Side
    dispatch_key: DispatchKey
    decision_ns: int
    arrival_ns: int
    end_ns: int
    status: Literal[OrderStatus.EXPIRED, OrderStatus.REJECTED]
    reason: str
    rejection_code: int | None
    decision_price: Decimal | None
    latency_model_version: str
    latency_source: str
    cost_model_version: str
    latency_sample_ref: str | None = None
    paired_result_ref: str | None = None

    def __post_init__(self) -> None:
        _matched_instrument(self.key)
        _matched_dispatch(self.dispatch_key)
        _trade_aggressor(self.side)
        for stamp in (self.decision_ns, self.arrival_ns, self.end_ns):
            _time(stamp)
        if not self.decision_ns <= self.arrival_ns <= self.end_ns:
            raise ValueError("original terminal decision/arrival/end chronology required")
        _matched_end_status(self.status)
        if self.status is OrderStatus.EXPIRED and self.rejection_code is not None:
            raise ValueError("an expired outcome cannot carry a rejection code")
        if self.rejection_code is not None and type(self.rejection_code) is not int:
            raise TypeError("original rejection code is a native integer")
        if self.decision_price is not None:
            _money(self.decision_price, positive=True)
        _matched_refs(
            self.end_ref,
            self.source_event_ref,
            self.reason,
            self.latency_model_version,
            self.latency_source,
            self.cost_model_version,
        )
        for ref in (self.latency_sample_ref, self.paired_result_ref):
            if ref is not None:
                _matched_refs(ref)


@dataclass(frozen=True, slots=True)
class CoreMatchedEndAudit:
    order_id: str
    ended: CoreMatchedEnd


def _gtd_terminal(row: CoreOrder, ended: CoreMatchedEnd) -> bool:
    expiry = row.request.good_till_date_ms
    return (
        row.status is OrderStatus.CANCELED
        and row.expiry_reason == "GTD"
        and ended.status is OrderStatus.EXPIRED
        and expiry is not None
        and expiry * NS_PER_MS <= row.updated_ns <= ended.end_ns
    )


@dataclass(frozen=True, slots=True)
class CoreMarkObservation:
    """Admitted original mark DATA without inventing a book or a capture receipt.

    Event and availability stay in their original UTC domains. The caller owns
    source admission/clock projection; this port cannot make a bar into L2 DATA.
    """

    source_event_ref: str
    key: InstrumentKey
    event_utc_ns: int
    available_utc_ns: int
    mark_price: Decimal
    source_sequence: int | None = None

    def __post_init__(self) -> None:
        _matched_refs(self.source_event_ref)
        _matched_instrument(self.key)
        _time(self.event_utc_ns)
        _time(self.available_utc_ns)
        if self.event_utc_ns > self.available_utc_ns:
            raise ValueError("original mark is not available before its source event")
        _money(self.mark_price, positive=True)
        if self.source_sequence is not None:
            _time(self.source_sequence)
            if self.source_sequence > MAX_INT64:
                raise ValueError("original mark sequence exceeds int64")


@dataclass(frozen=True, slots=True)
class CoreMarkState:
    observation: CoreMarkObservation
    applied_utc_ns: int

    def __post_init__(self) -> None:
        if type(self.observation) is not CoreMarkObservation:
            raise TypeError("original typed mark observation required")
        _time(self.applied_utc_ns)
        if self.applied_utc_ns < self.observation.available_utc_ns:
            raise ValueError("mark cannot be consumed before original availability")


@dataclass(frozen=True, slots=True)
class CoreMatchedFillAudit:
    """The original matched input linked to its actual shared financial fill."""

    order_id: str
    fill_index: int
    tier: Literal["T0", "T1"]
    profile: QueueProfile
    matched: CoreMatchedFill


@dataclass(frozen=True, slots=True)
class CoreSnapshot:
    """Complete native matching state; immutable, detached, no clock/authority."""

    profile: VenueProfile
    wallet: Decimal
    collateral: Decimal
    leverage: int
    quantity: Decimal
    entry_price: Decimal | None
    frame: MarketFrame | None
    orders: tuple[CoreOrder, ...]
    algos: tuple[CoreAlgo, ...]
    fills: tuple[CoreFill, ...]
    income: tuple[CoreIncome, ...]
    budget: tuple[tuple[Side, Decimal, Decimal], ...]
    funding_ids: tuple[str, ...]
    serial: int
    last_time_ns: int
    native_allocation: NativePaperAllocation | None = None
    maker_queues: tuple[CoreMakerQueue, ...] = ()
    fill_audits: tuple[CoreFillAudit, ...] = ()
    book_sequence: int | None = None
    trade_sequence: int | None = None
    matched_fill_audits: tuple[CoreMatchedFillAudit, ...] = ()
    matched_end_audits: tuple[CoreMatchedEndAudit, ...] = ()
    external_mark: CoreMarkState | None = None
    genesis_utc_ns: Annotated[int | None, Field(exclude_if=_absent_mark)] = None

    def __post_init__(self) -> None:
        self._position()
        self._orders()
        self._fills()
        self._income()
        self._liquidity()
        self._maker_state()

    def _maker_state(self) -> None:
        if self.profile.external_match is not None:
            self._matched_state()
            return
        if self.matched_fill_audits or self.matched_end_audits or self.external_mark is not None:
            raise ValueError("matched audits require the original external policy")
        policy = self.profile.maker_queue
        if policy is None:
            if (
                self.maker_queues
                or self.fill_audits
                or any(value is not None for value in (self.book_sequence, self.trade_sequence))
            ):
                raise ValueError("legacy model cannot carry FM2 queue facts")
            return
        if self.frame is not None and self.book_sequence is None:
            raise ValueError("FM2 state requires the original book sequence")
        for sequence in (self.book_sequence, self.trade_sequence):
            if sequence is not None:
                _time(sequence)
                if sequence > MAX_INT64:
                    raise ValueError("FM2 sequence exceeds native int64")
        by_order = {row.order_id: row for row in self.orders}
        identities: set[str] = set()
        for queued in self.maker_queues:
            order = by_order.get(queued.order_id)
            state = queued.state
            with localcontext(_MATH):
                remaining = (
                    None if order is None else order.request.quantity - order.executed_quantity
                )
            if (
                queued.order_id in identities
                or order is None
                or order.status not in _ACTIVE
                or not order.resting
                or state.policy != policy
                or state.order.side is not order.request.side
                or state.order.limit_price != order.request.price
                or state.order.quantity != order.request.quantity
                or state.remaining_quantity != remaining
                or state.book_sequence != self.book_sequence
                or state.trade_sequence != self.trade_sequence
            ):
                raise ValueError("FM2 queue/order/source linkage changed")
            identities.add(queued.order_id)
        self._maker_audits()

    def _maker_audits(self) -> None:
        policy = self.profile.maker_queue
        if policy is None:
            return
        expected = {
            index
            for index, fill in enumerate(self.fills)
            if fill.model_version == _FM2_MODEL_VERSION
        }
        seen: set[int] = set()
        for audit in self.fill_audits:
            _time(audit.fill_index)
            if audit.fill_index not in expected or audit.fill_index in seen:
                raise ValueError("FM2 audit must identify exactly one original fill")
            fill = self.fills[audit.fill_index]
            if (
                audit.order_id != fill.order_id
                or audit.profile != policy.profile
                or audit.price != fill.price
                or audit.quantity != fill.quantity
                or audit.utc_ns != fill.utc_ns
                or not audit.source_event_ref
                or audit.ahead_before < 0
                or audit.ahead_after < 0
            ):
                raise ValueError("FM2 audit differs from its actual native fill")
            seen.add(audit.fill_index)
        if seen != expected:
            raise ValueError("FM2 original fill audit is missing")

    def _matched_state(self) -> None:
        policy = self.profile.external_match
        if policy is None:
            raise ValueError("external matched policy required")
        if (
            self.maker_queues
            or self.fill_audits
            or any(value is not None for value in (self.book_sequence, self.trade_sequence))
        ):
            raise ValueError("T0/T1 matched state cannot invent T2 book/queue facts")
        self._matched_terminal_state()
        expected = {
            index
            for index, fill in enumerate(self.fills)
            if fill.model_version == _FM2_MODEL_VERSION and not fill.liquidation and not fill.adl
        }
        seen: set[int] = set()
        for audit in self.matched_fill_audits:
            _time(audit.fill_index)
            if audit.fill_index not in expected or audit.fill_index in seen:
                raise ValueError("matched audit must identify one original financial fill")
            fill = self.fills[audit.fill_index]
            if (
                audit.tier != policy.tier
                or audit.profile != policy.profile
                or audit.order_id != fill.order_id
                or audit.matched.price != fill.price
                or audit.matched.quantity != fill.quantity
                or audit.matched.maker is not fill.maker
                or audit.matched.match_ns != fill.utc_ns
                or audit.matched.key != self.profile.key
                or audit.matched.dispatch_key
                != next(
                    row.request.dispatch_key
                    for row in self.orders
                    if row.order_id == audit.order_id
                )
                or audit.matched.side
                is not next(
                    row.request.side for row in self.orders if row.order_id == audit.order_id
                )
            ):
                raise ValueError("matched audit differs from its original financial fill")
            seen.add(audit.fill_index)
        if seen != expected:
            raise ValueError("original matched fill audit is missing")

    def _matched_terminal_state(self) -> None:
        by_order = {row.order_id: row for row in self.orders}
        seen: set[str] = set()
        for audit in self.matched_end_audits:
            if type(audit) is not CoreMatchedEndAudit or type(audit.ended) is not CoreMatchedEnd:
                raise TypeError("original terminal audit required")
            ended, row = audit.ended, by_order.get(audit.order_id)
            if (
                ended.end_ref in seen
                or row is None
                or (row.status is not ended.status and not _gtd_terminal(row, ended))
                or row.request.dispatch_key != ended.dispatch_key
                or row.request.key != ended.key
                or row.request.side is not ended.side
                or (row.updated_ns != ended.end_ns and not _gtd_terminal(row, ended))
                or row.ready_ns != ended.arrival_ns
                or row.rejection_code != ended.rejection_code
                or (
                    ended.status is OrderStatus.EXPIRED
                    and row.expiry_reason != ended.reason
                    and not _gtd_terminal(row, ended)
                )
            ):
                raise ValueError("terminal outcome differs from its original order")
            seen.add(ended.end_ref)
        mark = self.external_mark
        if mark is not None and (
            type(mark) is not CoreMarkState
            or mark.observation.key != self.profile.key
            or mark.applied_utc_ns > self.last_time_ns
        ):
            raise ValueError("original mark snapshot chronology/key changed")

    def _position(self) -> None:
        if type(self.profile) is not VenueProfile or self.profile.capabilities.scope.book not in {
            RiskBook.PAPER,
            RiskBook.SIMULATION,
            RiskBook.BACKTEST,
        }:
            raise ValueError("snapshot requires exact synthetic profile")
        for value in (self.wallet, self.collateral, self.quantity):
            if type(value) is not Decimal or not value.is_finite():
                raise ValueError("snapshot financial state must retain finite native money")
        if (self.quantity == 0) != (self.entry_price is None):
            raise ValueError("flat/entry state linkage changed")
        if self.entry_price is not None and (
            type(self.entry_price) is not Decimal
            or not self.entry_price.is_finite()
            or self.entry_price <= 0
        ):
            raise ValueError("nonflat entry must be positive")
        if (
            type(self.leverage) is not int
            or not 1 <= self.leverage <= self.profile.brackets.tiers[0].max_leverage
        ):
            raise ValueError("snapshot leverage outside explicit profile")
        allocation = self.native_allocation
        if allocation is not None and (
            type(allocation) is not NativePaperAllocation
            or self.profile.capabilities.scope.book is not RiskBook.PAPER
            or (
                allocation.selected_leverage is not None
                and allocation.selected_leverage != self.leverage
            )
            or (
                allocation.selected_leverage is None
                and (self.quantity != 0 or self.collateral != 0 or self.leverage != 1)
            )
            or (self.quantity == 0 and allocation.principal != 0)
            or (self.quantity != 0 and allocation.principal <= 0)
        ):
            raise ValueError("native flat allocation/state linkage changed")
        _time(self.serial)
        _time(self.last_time_ns)
        if self.genesis_utc_ns is not None:
            _time(self.genesis_utc_ns)
            if self.genesis_utc_ns > self.last_time_ns:
                raise ValueError("original genesis cannot be later than native state")
        if self.frame is not None and (
            type(self.frame) is not MarketFrame or self.frame.utc_ns > self.last_time_ns
        ):
            raise ValueError("snapshot frame chronology changed")

    def _request(self, row: CoreOrder | CoreAlgo) -> None:
        request = row.request
        if (
            request.scope != self.profile.capabilities.scope
            or request.key != self.profile.key
            or request.envelope is not None
        ):
            raise ValueError("snapshot request scope/key/authority changed")
        _time(row.updated_ns)
        self._record_tag(row.model_version, row.calibration)
        if row.updated_ns > self.last_time_ns:
            raise ValueError("snapshot order time changed")

    def _record_tag(self, version: object, calibration: object) -> None:
        versions = (
            {1}
            if self.profile.maker_queue is None and self.profile.external_match is None
            else {1, 2}
        )
        if type(version) is not int or version not in versions or calibration != "UNCALIBRATED":
            raise ValueError("snapshot version/calibration changed")

    @staticmethod
    def _native_flags(*values: object) -> None:
        if any(type(value) is not bool for value in values):
            raise ValueError("snapshot native boolean fields changed")

    def _identity_bounds(self) -> None:
        numbers: set[int] = set()
        order_prefixes = {
            Ownership.OWN: ("SIM",),
            Ownership.EXCHANGE_LIQUIDATION: (
                "autoclose-PAPER",
                "autoclose-PAPER-funding-bankruptcy-UNCALIBRATED",
            ),
            Ownership.EXCHANGE_ADL: ("adl-SIM",),
        }
        identities: list[tuple[str, tuple[str, ...]]] = [
            (row.order_id, order_prefixes.get(row.ownership, ())) for row in self.orders
        ]
        identities.extend((row.algo_id, ("ALGO",)) for row in self.algos)
        for identity, prefixes in identities:
            if type(identity) is not str:
                raise ValueError("snapshot identity must be native text")
            stems = tuple(prefix + "-" + self.profile.key.text + "-" for prefix in prefixes)
            stem = next((value for value in stems if identity.startswith(value)), None)
            suffix = "" if stem is None else identity.removeprefix(stem)
            if not suffix or not suffix.isascii() or not suffix.isdecimal():
                raise ValueError("snapshot identity namespace changed")
            number = int(suffix)
            if str(number) != suffix or not 1 <= number <= self.serial or number in numbers:
                raise ValueError("snapshot serial cannot precede or alias a recorded identity")
            numbers.add(number)

    def _orders(self) -> None:
        if (
            type(self.orders) is not tuple
            or type(self.algos) is not tuple
            or any(type(row) is not CoreOrder for row in self.orders)
            or any(type(row) is not CoreAlgo for row in self.algos)
        ):
            raise TypeError("snapshot needs exact native order tuples")
        if (
            len({r.order_id for r in self.orders}) != len(self.orders)
            or len({r.algo_id for r in self.algos}) != len(self.algos)
            or self.serial < len(self.orders) + len(self.algos)
        ):
            raise ValueError("snapshot identities/serial changed")
        for order in self.orders:
            self._request(order)
            if (
                type(order.request) is not OrderRequest
                or type(order.status) is not OrderStatus
                or type(order.ownership) is not Ownership
            ):
                raise ValueError("snapshot native order fields changed")
            self._native_flags(order.resting)
            _time(order.ready_ns)
            if order.executed_quantity > order.request.quantity or any(
                f.order_id != order.order_id for f in order.fills
            ):
                raise ValueError("snapshot order fill linkage changed")
        self._identity_bounds()
        by_order = {r.order_id: r for r in self.orders}
        for algo in self.algos:
            self._request(algo)
            if (
                type(algo.request) is not AlgoRequest
                or type(algo.status) is not AlgoStatus
                or type(algo.activated) is not bool
            ):
                raise ValueError("snapshot native conditional fields changed")
            if algo.child_order_id is not None and (
                algo.child_order_id not in by_order
                or by_order[algo.child_order_id].request.client_id != algo.request.client_id
            ):
                raise ValueError("snapshot conditional child linkage changed")

    def _fills(self) -> None:
        if type(self.fills) is not tuple or any(type(row) is not CoreFill for row in self.fills):
            raise TypeError("snapshot needs exact native fill tuple")
        if Counter(f for row in self.orders for f in row.fills) != Counter(self.fills):
            raise ValueError("snapshot order/global fill history differs")
        for fill in self.fills:
            _time(fill.utc_ns)
            self._fill_provenance(fill)
            self._native_flags(fill.maker, fill.liquidation, fill.adl, fill.gap_replay)
            if fill.gap_replay and self.profile.capabilities.scope.book is not RiskBook.PAPER:
                raise ValueError("outage replay provenance is PAPER only")
            self._record_tag(fill.model_version, fill.calibration)
            for value in (fill.quantity, fill.price, fill.commission, fill.realized_pnl):
                if type(value) is not Decimal or not value.is_finite():
                    raise ValueError("snapshot fill financial value changed")
            if fill.quantity <= 0 or fill.price <= 0 or fill.utc_ns > self.last_time_ns:
                raise ValueError("snapshot fill native facts changed")
            if self.profile.capabilities.scope.book is RiskBook.PAPER and fill.adl:
                raise ValueError("Paper does not model ADL")

    @staticmethod
    def _fill_provenance(fill: CoreFill) -> None:
        if fill.liquidation:
            allowed = {
                ("SYNTHETIC_COMPUTED_BOUNDARY", "COMPUTED_BOUNDARY"),
                ("SYNTHETIC_FUNDING_BANKRUPTCY", "INJECTED_OBSERVED_MARK"),
            }
            if fill.adl or (fill.liquidation_reason, fill.liquidation_price_source) not in allowed:
                raise ValueError("snapshot liquidation provenance changed")
        elif fill.liquidation_reason is not None or fill.liquidation_price_source is not None:
            raise ValueError("snapshot non-liquidation carries liquidation metadata")

    def _income(self) -> None:
        if (
            type(self.income) is not tuple
            or any(type(row) is not CoreIncome for row in self.income)
            or type(self.funding_ids) is not tuple
        ):
            raise TypeError("snapshot needs exact native funding tuples")
        if (
            len(set(self.funding_ids)) != len(self.funding_ids)
            or len(self.income) != len(self.funding_ids)
            or set(self.funding_ids) != {row.transaction_id for row in self.income}
        ):
            raise ValueError("snapshot funding dedupe/history differs")
        for row in self.income:
            _time(row.utc_ns)
            self._record_tag(row.model_version, row.calibration)
            if (
                type(row.transaction_id) is not str
                or not row.transaction_id
                or row.income_type != "FUNDING_FEE"
            ):
                raise ValueError("snapshot funding native identity/type changed")
            prefix = row.fill_count_at_income
            if prefix is not None:
                if type(prefix) is not int or not 0 <= prefix <= len(self.fills):
                    raise ValueError("snapshot funding original fill prefix is out of range")
                if any(fill.utc_ns > row.utc_ns for fill in self.fills[:prefix]) or any(
                    fill.utc_ns < row.utc_ns for fill in self.fills[prefix:]
                ):
                    raise ValueError("snapshot funding original fill prefix time changed")
        if any(
            type(row.amount) is not Decimal
            or not row.amount.is_finite()
            or row.utc_ns > self.last_time_ns
            for row in self.income
        ):
            raise ValueError("snapshot funding money/time changed")

    def _liquidity(self) -> None:
        if type(self.budget) is not tuple:
            raise TypeError("snapshot immutable liquidity required")
        if self.frame is None:
            if self.budget:
                raise ValueError("snapshot budget without observed book")
            return
        maximum = {
            (side, level.price): level.quantity
            for side, levels in ((Side.BUY, self.frame.asks), (Side.SELL, self.frame.bids))
            for level in levels
        }
        if len({(side, price) for side, price, _ in self.budget}) != len(self.budget) or {
            (side, price) for side, price, _ in self.budget
        } != set(maximum):
            raise ValueError("snapshot budget book identity changed")
        for side, price, quantity in self.budget:
            if (
                type(side) is not Side
                or type(price) is not Decimal
                or type(quantity) is not Decimal
                or not quantity.is_finite()
                or not 0 <= quantity <= maximum[(side, price)]
            ):
                raise ValueError("snapshot liquidity outside observed book")

    def detached(self) -> Self:
        profile = VenueProfile.model_validate_json(
            self.profile.model_dump_json(warnings="error"), strict=True
        )
        orders = tuple(
            replace(
                row,
                request=OrderRequest.model_validate_json(
                    row.request.model_dump_json(warnings="error"), strict=True
                ),
                fills=tuple(replace(fill) for fill in row.fills),
            )
            for row in self.orders
        )
        algos = tuple(
            replace(
                row,
                request=AlgoRequest.model_validate_json(
                    row.request.model_dump_json(warnings="error"), strict=True
                ),
            )
            for row in self.algos
        )
        frame = (
            None
            if self.frame is None
            else replace(
                self.frame,
                bids=tuple(replace(r) for r in self.frame.bids),
                asks=tuple(replace(r) for r in self.frame.asks),
            )
        )
        return replace(
            self,
            profile=profile,
            orders=orders,
            algos=algos,
            frame=frame,
            fills=tuple(replace(row) for row in self.fills),
            income=tuple(replace(row) for row in self.income),
        )


class VenueCore:
    """One isolated instrument; shared engine for Sim and the later Paper adapter."""

    def __init__(
        self,
        profile: VenueProfile,
        clock: Clock,
        *,
        wallet: Decimal,
        isolated_collateral: Decimal,
        leverage: int,
        closed_client_id_reusable: bool = False,
        native_flat_pool: bool = False,
    ) -> None:
        if type(profile) is not VenueProfile:
            raise TypeError("profile must be the native immutable data contract")
        if type(closed_client_id_reusable) is not bool:
            raise TypeError("the client id reuse switch is an explicit native boolean")
        self.profile = VenueProfile.model_validate(profile, strict=True)
        if profile.capabilities.scope.book not in {
            RiskBook.SIMULATION,
            RiskBook.BACKTEST,
            RiskBook.PAPER,
        }:
            raise ValueError("an uncalibrated synthetic engine never operates a LIVE book")
        _money(wallet, positive=True)
        if type(native_flat_pool) is not bool:
            raise TypeError("native flat mode is an explicit data variant")
        _money(isolated_collateral, positive=not native_flat_pool)
        if native_flat_pool and (
            profile.capabilities.scope.book is not RiskBook.PAPER
            or isolated_collateral != 0
            or leverage != 1
        ):
            raise ValueError(
                "native flat initialization requires zero allocation/unselected divisor"
            )
        if (
            isolated_collateral > wallet
            or type(leverage) is not int
            or not 1 <= leverage <= profile.brackets.tiers[0].max_leverage
        ):
            raise ValueError("explicit collateral must be funded and leverage positive")
        self.clock = clock
        self.wallet = wallet
        self.collateral = isolated_collateral
        self.leverage = leverage
        self.native_allocation = pristine_native_allocation() if native_flat_pool else None
        self.quantity = _ZERO
        self.entry_price: Decimal | None = None
        self.frame: MarketFrame | None = None
        self.orders: dict[str, CoreOrder] = {}
        self.algos: dict[str, CoreAlgo] = {}
        self.income: list[CoreIncome] = []
        self.fills: list[CoreFill] = []
        self._budget: dict[tuple[Side, Decimal], Decimal] = {}
        self._funding_ids: set[str] = set()
        self._serial = 0
        self._last_time = self._now()
        self._genesis_utc_ns = self._last_time if self.model_version == _FM2_MODEL_VERSION else None
        # Same switch as FakeBinance: False refuses every earlier own id with -4116; True
        # refuses only an id whose order is still working, so a resend after a terminal
        # order executes again (a duplicate-order defect stays visible).
        self.closed_client_id_reusable = closed_client_id_reusable
        self._trigger_refusals: set[str] = set()
        self._maker_queues: dict[str, MakerQueue] = {}
        self.fill_audits: list[CoreFillAudit] = []
        self._book_sequence: int | None = None
        self._trade_sequence: int | None = None
        self._active_trade: CoreTrade | None = None
        self._active_queue_audit: tuple[Decimal, Decimal, QueueReason] | None = None
        self.matched_fill_audits: list[CoreMatchedFillAudit] = []
        self._active_matched: CoreMatchedFill | None = None
        self.matched_end_audits: list[CoreMatchedEndAudit] = []
        self.external_mark: CoreMarkState | None = None

    def _now(self) -> int:
        value = self.clock.now_utc_ns()
        _time(value)
        return value

    @property
    def inverse(self) -> bool:
        return self.profile.qty_unit is QuantityUnit.CONTRACT_INVERSE

    @property
    def model_version(self) -> Literal[1, 2]:
        return (
            1
            if self.profile.maker_queue is None and self.profile.external_match is None
            else _FM2_MODEL_VERSION
        )

    def _sync_queue(self, row: CoreOrder) -> None:
        policy, frame = self.profile.maker_queue, self.frame
        if (
            policy is None
            or frame is None
            or row.status not in _ACTIVE
            or not row.resting
            or row.request.price is None
            or row.ready_ns > self._now()
        ):
            self._maker_queues.pop(row.order_id, None)
            return
        if row.order_id in self._maker_queues:
            return
        sequence = self._book_sequence
        if sequence is None:
            raise ValueError("FM2 queue placement requires its original book sequence")
        levels = frame.bids if row.request.side is Side.BUY else frame.asks
        displayed = next(
            (level.quantity for level in levels if level.price == row.request.price), _ZERO
        )
        with localcontext(_MATH):
            remaining = row.request.quantity - row.executed_quantity
        placed = start_queue(
            QueueOrder(row.request.side, row.request.price, row.request.quantity),
            policy,
            displayed_quantity=displayed,
            book_sequence=sequence,
            trade_sequence=self._trade_sequence,
        )
        self._maker_queues[row.order_id] = replace(placed, remaining_quantity=remaining)

    def _observe_queue_book(self, frame: MarketFrame, sequence: int) -> None:
        for identity, queued in tuple(self._maker_queues.items()):
            levels = frame.bids if queued.order.side is Side.BUY else frame.asks
            displayed = next(
                (level.quantity for level in levels if level.price == queued.order.limit_price),
                _ZERO,
            )
            self._maker_queues[identity] = apply_book(
                queued, sequence=sequence, displayed_quantity=displayed
            )

    def preflight_trade(self, trade: CoreTrade) -> None:
        """Check the original print admission without moving time or financial state."""
        if self.profile.maker_queue is None or self.frame is None:
            raise ValueError("FM2 trade input requires an explicitly configured observed model")
        if self._trade_sequence is not None and trade.sequence <= self._trade_sequence:
            raise ValueError("original FM2 trade sequence did not advance")

    def observe_trade(self, trade: CoreTrade) -> None:
        """Apply an admitted original print through the existing financial engine.

        The print's event UTC and each order's captured ready UTC share the
        exchange domain; neither is compared to monotonic time or a fresh offset.
        Earlier prints move the original sequence but cannot fill that order.
        """
        self.preflight_trade(trade)
        with self._atomic():
            self.advance()
            available = trade.quantity
            pending = sorted(
                self._maker_queues, key=lambda identity: self.orders[identity].ready_ns
            )
            for identity in pending:
                row, queued = self.orders[identity], self._maker_queues[identity]
                if trade.event_utc_ns < row.ready_ns:
                    self._maker_queues[identity] = replace(queued, trade_sequence=trade.sequence)
                    continue
                at_price = trade.price == queued.order.limit_price
                amount = available if at_price else trade.quantity
                if not amount:
                    self._maker_queues[identity] = replace(queued, trade_sequence=trade.sequence)
                    continue
                step = apply_trade(
                    queued,
                    sequence=trade.sequence,
                    price=trade.price,
                    quantity=amount,
                    aggressor=trade.aggressor,
                )
                candidate = step.state
                if step.fill_quantity:
                    self._active_trade = trade
                    self._active_queue_audit = (
                        queued.ahead_quantity,
                        candidate.ahead_quantity,
                        step.reason,
                    )
                    try:
                        result = self._execute(
                            row,
                            proposed_plan=[(queued.order.limit_price, step.fill_quantity, True)],
                        )
                    finally:
                        self._active_trade = None
                        self._active_queue_audit = None
                    self.orders[identity] = result
                    with localcontext(_MATH):
                        actual = result.executed_quantity - row.executed_quantity
                        if at_price:
                            available -= actual
                        remaining = result.request.quantity - result.executed_quantity
                    if result.status not in _ACTIVE:
                        self._maker_queues.pop(identity)
                        continue
                    candidate = replace(candidate, remaining_quantity=remaining)
                self._maker_queues[identity] = candidate
            self._trade_sequence = trade.sequence

    def _identity(self, prefix: str) -> str:
        self._serial += 1
        return f"{prefix}-{self.profile.key.text}-{self._serial}"

    def notional(self, quantity: Decimal, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            units = abs(quantity) * self.profile.contract_value
            return units if self.inverse else units * price

    def margin_value(self, quantity: Decimal, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            notional = self.notional(quantity, price)
            return notional / price if self.inverse else notional

    def unrealized(self, price: Decimal) -> Decimal:
        if not self.quantity or self.entry_price is None:
            return _ZERO
        with localcontext(_MATH):
            if self.inverse:
                return (
                    self.quantity * self.profile.contract_value * (1 / self.entry_price - 1 / price)
                )
            return self.quantity * self.profile.contract_value * (price - self.entry_price)

    def maintenance(self, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            table = self.profile.brackets
            size = (
                self.notional(self.quantity, price)
                if table.basis is BracketBasis.NOTIONAL
                else abs(self.quantity)
            )
            tier = next((tier for tier in table.tiers if tier.floor <= size < tier.cap), None)
            if tier is None and size >= table.tiers[-1].cap:
                # As P4 liquidation_price: a size that a mark move carries at or above the last
                # cap is measured on the last tier; the table never refuses an open position.
                tier = table.tiers[-1]
            if tier is None:
                raise ValueError("position exceeds the explicitly supplied bracket table")
            amount = max(
                _ZERO, self.notional(self.quantity, price) * tier.maint_margin_ratio - tier.cum
            )
            return amount / price if self.inverse else amount

    def liquidation_price(self) -> Decimal | None:
        return self.liquidation_result()[1]

    def liquidation_result(self) -> tuple[LiquidationStatus | None, Decimal | None]:
        """The current synthetic boundary, distinguishing a proven absent root from unknown.

        The numeric calculation is the same one used by the price-only facade. An exhausted
        tier search alone is not NONE: only a supported, nonflat, fully observed and fully
        collateralized position with a consistent entry tier and no positive candidate has it.
        """
        if not self.quantity or self.entry_price is None:
            return None, None
        with localcontext(_MATH):
            magnitude = abs(self.quantity) * self.profile.contract_value
            sign = _ONE if self.quantity > 0 else -_ONE
            no_positive_root = True
            for tier in self.profile.brackets.tiers:
                rate, cum = tier.maint_margin_ratio, tier.cum
                if self.inverse:
                    denominator = self.collateral + sign * magnitude / self.entry_price
                    if not denominator:
                        continue
                    price = (sign * magnitude + magnitude * rate - cum) / denominator
                else:
                    denominator = magnitude * (sign - rate)
                    price = (
                        sign * magnitude * self.entry_price - self.collateral - cum
                    ) / denominator
                if price <= 0:
                    continue
                no_positive_root = False
                size = (
                    self.notional(self.quantity, price)
                    if self.profile.brackets.basis is BracketBasis.NOTIONAL
                    else abs(self.quantity)
                )
                if tier.floor <= size < tier.cap:
                    return LiquidationStatus.PRICE, price
            supported_none = (self.inverse and sign < 0) or (not self.inverse and sign > 0)
            if (
                no_positive_root
                and supported_none
                and self._observed_mark_price() is not None
                and self.collateral >= self.margin_value(self.quantity, self.entry_price)
            ):
                entry_size = (
                    self.notional(self.quantity, self.entry_price)
                    if self.profile.brackets.basis is BracketBasis.NOTIONAL
                    else abs(self.quantity)
                )
                if any(tier.floor <= entry_size < tier.cap for tier in self.profile.brackets.tiers):
                    return LiquidationStatus.NONE, None
            return None, None

    def _check_request(self, request: OrderRequest) -> None:
        if (
            type(request) is not OrderRequest
            or request.key != self.profile.key
            or request.scope != self.profile.capabilities.scope
        ):
            raise ValueError(
                "the native order must match the explicit profile scope and instrument"
            )
        p = self.profile
        with localcontext(_MATH):
            if (
                not p.minimum_quantity <= request.quantity <= p.maximum_quantity
                or request.quantity % p.quantity_step
            ):
                raise ValueError("quantity violates the explicit native filters")
            market_min = p.market_minimum_quantity
            market_max = p.market_maximum_quantity
            market_step = p.market_quantity_step
            if request.order_type is OrderKind.MARKET and (
                market_min is not None or market_max is not None or market_step is not None
            ):
                if market_min is None or market_max is None or market_step is None:
                    raise ValueError("market quantity filters must be supplied together")
                if (
                    not market_min <= request.quantity <= market_max
                    or request.quantity % market_step
                ):
                    raise ValueError("quantity violates the explicit native filters")
            if request.price is not None and request.price % p.price_tick:
                raise ValueError("limit price violates the explicit tick")
            if self.inverse and request.quantity % 1:
                raise ValueError("inverse quantities are integer contracts")
        if request.tif is TimeInForce.GTD and not p.capabilities.gtd:
            raise ValueError("GTD is not supported by the supplied profile")
        if request.tif is TimeInForce.GTX and p.capabilities.post_only_tif is not TimeInForce.GTX:
            raise ValueError("post-only is not supported by the supplied profile")

    def _validated_order(self, request: OrderRequest) -> OrderRequest:
        if type(request) is not OrderRequest:
            raise TypeError("order requires its exact native request model")
        request = OrderRequest.model_validate(request, strict=True)
        self._check_request(request)
        return request

    def _register_order(self, request: OrderRequest, *, ready_ns: int | None = None) -> CoreOrder:
        if any(
            row.request.client_id == request.client_id
            and (row.status in _ACTIVE or not self.closed_client_id_reusable)
            for row in self.own_orders()
        ):
            raise VenueRefusal(-4116, "duplicate client id never re-executes")
        now = self._now()
        row = CoreOrder(
            self._identity("SIM"),
            request,
            OrderStatus.NEW,
            (),
            now + self.profile.latency_ns if ready_ns is None else ready_ns,
            now,
            resting=False,
            expiry_reason=None,
            rejection_code=None,
            model_version=self.model_version,
        )
        self.orders[row.order_id] = row
        return row

    def accept(self, request: OrderRequest) -> CoreOrder:
        if self.profile.external_match is not None:
            raise ValueError("T0/T1 uses its original matched booking input")
        row = self._register_order(self._validated_order(request))
        self.advance()
        return self.orders[row.order_id]

    def _matched_order(self, request: OrderRequest) -> CoreOrder | None:
        bound = tuple(
            row
            for row in self.own_orders()
            if row.request.client_id == request.client_id
            or row.request.dispatch_key == request.dispatch_key
        )
        if len(bound) > 1 or (bound and bound[0].request != request):
            raise ValueError("matched request changed its original client/dispatch identity")
        return bound[0] if bound else None

    def _matched_replay(self, request: OrderRequest, matched: CoreMatchedFill) -> CoreOrder | None:
        old = next(
            (
                audit
                for audit in self.matched_fill_audits
                if audit.matched.match_ref == matched.match_ref
            ),
            None,
        )
        if old is None:
            return None
        row = self.orders[old.order_id]
        if old.matched != matched or row.request != request:
            raise ValueError("matched fill identity changed its original input")
        return row

    @staticmethod
    def _matched_order_facts(matched: CoreMatchedFill | CoreMatchedEnd) -> tuple[object, ...]:
        return (
            matched.key,
            matched.side,
            matched.dispatch_key,
            matched.decision_ns,
            matched.arrival_ns,
            matched.decision_price,
            matched.latency_model_version,
            matched.latency_source,
            matched.cost_model_version,
            matched.latency_sample_ref,
            matched.paired_result_ref,
        )

    def _check_matched_origin(
        self, row: CoreOrder, matched: CoreMatchedFill | CoreMatchedEnd
    ) -> None:
        first = next(
            (audit.matched for audit in self.matched_fill_audits if audit.order_id == row.order_id),
            None,
        )
        if first is None or self._matched_order_facts(first) != self._matched_order_facts(matched):
            raise ValueError("partial match changed the original order decision/model facts")

    def _check_matched_time(
        self, request: OrderRequest, matched: CoreMatchedFill, row: CoreOrder | None
    ) -> None:
        if row is not None and (row.status not in _ACTIVE or row.ready_ns != matched.arrival_ns):
            raise ValueError("matched fill does not belong to this active original order")
        if matched.match_ns != self._now() or matched.match_ns < self._last_time:
            raise ValueError("matched fill requires its original captured replay instant")
        if request.good_till_date_ms is not None and (
            matched.match_ns // NS_PER_MS >= request.good_till_date_ms
        ):
            raise ValueError("matched fill follows the original immutable GTD expiry")

    def _check_matched_quantity(
        self, request: OrderRequest, matched: CoreMatchedFill, row: CoreOrder | None
    ) -> None:
        with localcontext(_MATH):
            executed = _ZERO if row is None else row.executed_quantity
            remaining = request.quantity - executed
            if matched.quantity > remaining or matched.quantity % self.profile.quantity_step:
                raise ValueError("matched quantity exceeds remaining order or original lot step")
            if request.tif is TimeInForce.FOK and matched.quantity != remaining:
                raise VenueRefusal(-5021, "original FOK cannot book a partial match")
            if request.reduce_only and matched.quantity > self._reducible(request):
                raise VenueRefusal(-2022, "original reduce-only match cannot flip exposure")

    @staticmethod
    def _check_matched_price(request: OrderRequest, matched: CoreMatchedFill) -> None:
        if request.price is not None and (
            matched.price > request.price
            if request.side is Side.BUY
            else matched.price < request.price
        ):
            raise ValueError("matched price exceeds the original limit")
        if request.tif is TimeInForce.GTX and not matched.maker:
            raise VenueRefusal(-5022, "original post-only order cannot book a taker match")

    @staticmethod
    def _finish_matched(row: CoreOrder, matched: CoreMatchedFill) -> CoreOrder:
        request = row.request
        if (
            matched.final
            and row.status is not OrderStatus.FILLED
            and (
                request.order_type is OrderKind.MARKET
                or request.tif in {TimeInForce.IOC, TimeInForce.FOK}
            )
        ):
            return replace(
                row,
                status=OrderStatus.EXPIRED,
                expiry_reason="9" if request.order_type is OrderKind.MARKET else "IOC_REMAINDER",
                updated_ns=matched.match_ns,
            )
        return replace(row, resting=True)

    def book_matched(self, request: OrderRequest, matched: CoreMatchedFill) -> CoreOrder:
        """Book an already-matched T0/T1 fill through the one financial engine.

        The original matcher owns fill selection and model costs. This port
        preserves its exact price, time, original request and once identity; it
        neither walks an E10 book nor adds latency a second time.
        """
        if self.profile.external_match is None or self.profile.capabilities.scope.book not in {
            RiskBook.SIMULATION,
            RiskBook.BACKTEST,
        }:
            raise ValueError("matched booking requires isolated T0/T1 simulation policy")
        if type(matched) is not CoreMatchedFill:
            raise TypeError("original typed matched fill required")
        request = self._validated_order(request)
        if (
            matched.key != request.key
            or matched.side is not request.side
            or matched.dispatch_key != request.dispatch_key
        ):
            raise ValueError("matched instrument/side/dispatch differs from the original request")
        replay = self._matched_replay(request, matched)
        if replay is not None:
            return replay
        row = self._matched_order(request)
        if row is not None:
            self._check_matched_origin(row, matched)
        self._check_matched_time(request, matched, row)
        self._check_matched_quantity(request, matched, row)
        self._check_matched_price(request, matched)
        plan = [(matched.price, matched.quantity, matched.maker)]
        valid = self._preflight_plan(request, plan, exact_prices=True)
        with localcontext(_MATH):
            reference = request.price if request.price is not None else matched.arrival_price
            valid = valid and (
                request.reduce_only
                or self.notional(request.quantity, reference) >= self.profile.minimum_notional
            )
        with self._atomic():
            if row is None:
                row = self._register_order(request, ready_ns=matched.arrival_ns)
            if not valid:
                row = replace(
                    row,
                    status=OrderStatus.REJECTED,
                    rejection_code=-2019,
                    updated_ns=matched.match_ns,
                )
            else:
                previous = self._active_matched
                self._active_matched = matched
                try:
                    row = self._book_fills(row, plan, exact_prices=True)
                finally:
                    self._active_matched = previous
                row = self._finish_matched(row, matched)
            self.orders[row.order_id] = row
            self._last_time = matched.match_ns
            return row

    def book_matched_terminal(self, request: OrderRequest, ended: CoreMatchedEnd) -> CoreOrder:
        """Record an original matcher terminal outcome without inventing a fill.

        The matcher supplies its actual terminal reason/code. No price, fee,
        financial exposure or new matching pass is produced for a no-fill IOC.
        """
        if self.profile.external_match is None:
            raise ValueError("terminal matched input requires isolated T0/T1 policy")
        if type(ended) is not CoreMatchedEnd:
            raise TypeError("original typed terminal outcome required")
        request = self._validated_order(request)
        if (
            ended.key != request.key
            or ended.side is not request.side
            or ended.dispatch_key != request.dispatch_key
        ):
            raise ValueError("terminal instrument/side/dispatch differs from the original request")
        previous = next(
            (a for a in self.matched_end_audits if a.ended.end_ref == ended.end_ref), None
        )
        if previous is not None:
            replay = self.orders[previous.order_id]
            if previous.ended != ended or replay.request != request:
                raise ValueError("terminal outcome identity changed its original input")
            return replay
        row = self._matched_order(request)
        gtd_terminal = row is not None and _gtd_terminal(row, ended)
        if row is not None:
            self._check_matched_origin(row, ended)
            if (row.status not in _ACTIVE and not gtd_terminal) or row.ready_ns != ended.arrival_ns:
                raise ValueError("terminal outcome does not belong to this active original order")
            if row.fills and ended.status is OrderStatus.REJECTED:
                raise ValueError("an already-filled order cannot become rejected")
        if ended.end_ns != self._now() or ended.end_ns < self._last_time:
            raise ValueError("terminal outcome requires its original captured replay instant")
        with self._atomic():
            if row is None:
                row = self._register_order(request, ready_ns=ended.arrival_ns)
            if not gtd_terminal:
                row = replace(
                    row,
                    status=ended.status,
                    updated_ns=ended.end_ns,
                    expiry_reason=ended.reason if ended.status is OrderStatus.EXPIRED else None,
                    rejection_code=ended.rejection_code,
                )
            self.orders[row.order_id] = row
            self.matched_end_audits.append(CoreMatchedEndAudit(row.order_id, ended))
            self._last_time = ended.end_ns
            return row

    def own_orders(self) -> tuple[CoreOrder, ...]:
        """Orders this account sent; exchange liquidation/ADL rows never answer a client id."""
        return tuple(row for row in self.orders.values() if row.ownership is Ownership.OWN)

    def cancel(self, order_id: str) -> CoreOrder:
        row = self.orders[order_id]
        if row.status in _ACTIVE:
            now = self._now()
            if now < self._last_time:
                raise ValueError("synthetic exchange time cannot move backwards")
            row = replace(row, status=OrderStatus.CANCELED, updated_ns=now)
            self.orders[order_id] = row
            self._maker_queues.pop(order_id, None)
            self._last_time = now
        return row

    def _post_only_crosses(self, request: OrderRequest) -> bool:
        frame = self.frame
        if frame is None or request.tif is not TimeInForce.GTX or request.price is None:
            return False
        side = frame.asks if request.side is Side.BUY else frame.bids
        if not side:
            return False
        best = side[0].price
        return best <= request.price if request.side is Side.BUY else best >= request.price

    def revise(
        self, order_id: str, *, quantity: Decimal | None, price: Decimal | None
    ) -> CoreOrder:
        if self.profile.external_match is not None:
            raise ValueError("external matcher owns T0/T1 amendments and new arrival facts")
        row = self.orders[order_id]
        if row.status not in _ACTIVE:
            raise VenueRefusal(-2011, "only a working order can be amended")
        if row.request.order_type is not OrderKind.LIMIT:
            raise VenueRefusal(-5025, "only a working LIMIT can be amended")
        data = {name: getattr(row.request, name) for name in OrderRequest.model_fields}
        if quantity is not None:
            data["quantity"] = quantity
        if price is not None:
            data["price"] = price
        request = OrderRequest.model_validate(data, strict=True)
        self._check_request(request)
        if (request.quantity, request.price) == (row.request.quantity, row.request.price):
            raise VenueRefusal(-5027, "an amend must change quantity or price")
        now = self._now()
        self._maker_queues.pop(order_id, None)
        if request.quantity <= row.executed_quantity or self._post_only_crosses(request):
            # Binance modify: a new quantity at or below the executed one, or a GTX price
            # that would execute at once, cancels the working order (FakeBinance _modify).
            row = replace(row, request=request, status=OrderStatus.CANCELED, updated_ns=now)
            self.orders[order_id] = row
            return row
        row = replace(
            row,
            request=request,
            ready_ns=now + self.profile.latency_ns,
            # A post-only order checked at the amend never takes later: it rests as maker.
            resting=request.tif is TimeInForce.GTX,
            updated_ns=now,
        )
        self.orders[order_id] = row
        self.advance()
        return self.orders[order_id]

    def _reducible(self, request: OrderRequest) -> Decimal:
        if not request.reduce_only:
            return request.quantity
        if not self.quantity or (request.side is Side.BUY) == (self.quantity > 0):
            return _ZERO
        return min(request.quantity, abs(self.quantity))

    def _plan(self, row: CoreOrder) -> list[tuple[Decimal, Decimal, bool]]:
        frame = self.frame
        if frame is None:
            return []
        if self.profile.maker_queue is not None and row.resting:
            return []
        request = row.request
        side = frame.asks if request.side is Side.BUY else frame.bids
        remaining = min(request.quantity - row.executed_quantity, self._reducible(request))
        plan: list[tuple[Decimal, Decimal, bool]] = []
        with localcontext(_MATH):
            low = frame.mark_price * (1 - self.profile.market_take_bound)
            high = frame.mark_price * (1 + self.profile.market_take_bound)
            for level in side:
                if request.order_type is OrderKind.MARKET and not low <= level.price <= high:
                    continue
                if request.price is not None:
                    crosses = (
                        level.price <= request.price
                        if request.side is Side.BUY
                        else level.price >= request.price
                    )
                    if row.resting:
                        crosses = (
                            level.price < request.price
                            if request.side is Side.BUY
                            else level.price > request.price
                        )
                    if not crosses:
                        break
                amount = min(remaining, self._budget.get((request.side, level.price), _ZERO))
                if amount:
                    plan.append((level.price, amount, row.resting))
                    remaining -= amount
                if remaining == 0:
                    break
        return plan

    def _booking(
        self, signed: Decimal, price: Decimal, fee: Decimal
    ) -> tuple[Decimal, Decimal | None, Decimal]:
        old, entry = self.quantity, self.entry_price
        with localcontext(_MATH):
            new = old + signed
            realized = _ZERO
            if old and entry is not None and old * signed < 0:
                closed = min(abs(old), abs(signed))
                sign = _ONE if old > 0 else -_ONE
                realized = (
                    sign
                    * closed
                    * self.profile.contract_value
                    * ((1 / entry - 1 / price) if self.inverse else (price - entry))
                )
            if not new:
                new_entry = None
            elif not old or old * new < 0:
                new_entry = price
            elif old * signed > 0 and entry is not None:
                new_entry = (
                    (abs(old) + abs(signed)) / (abs(old) / entry + abs(signed) / price)
                    if self.inverse
                    else (abs(old) * entry + abs(signed) * price) / abs(new)
                )
            else:
                new_entry = entry
            return new, new_entry, realized - fee

    def select_native_leverage(self, leverage: int) -> None:
        """Record the actual original setting; DATA grants no dispatch."""
        current = self.native_allocation
        if current is None:
            raise ValueError("native allocation variant required")
        if (
            type(leverage) is not int
            or not 1 <= leverage <= self.profile.brackets.tiers[0].max_leverage
            or self.quantity != 0
            or any(row.status in _ACTIVE for row in self.orders.values())
        ):
            raise ValueError("native leverage selection requires the original quiet state")
        self.leverage = leverage
        self.native_allocation = NativePaperAllocation(
            kind="NATIVE_FLAT_POOL_V1", selected_leverage=leverage, principal=Decimal(0)
        )

    def _native_fill_allocation(
        self, new: Decimal, price: Decimal, change: Decimal
    ) -> tuple[NativePaperAllocation, Decimal] | None:
        """Transfer posted principal without a wallet credit or second fee.

        Original booking supplies the net realized PnL/fee change. The same
        helper runs in preflight and actual fill. The original same-pool
        financial publication must fund the resulting cut before any effect.
        """
        current = self.native_allocation
        if current is None:
            return None
        old = self.quantity
        if not new:
            principal = Decimal(0)
            collateral = min(Decimal(0), self.collateral + change)
        elif not old or old * new < 0 or abs(new) > abs(old):
            if current.selected_leverage is None or current.selected_leverage != self.leverage:
                raise ValueError("native entry requires the actual selected leverage")
            same = old != 0 and old * new > 0
            increase = abs(new) - abs(old) if same else abs(new)
            added = self.margin_value(increase, price) / self.leverage
            principal = current.principal + added if same else added
            collateral = self.collateral + added if same else added
        else:
            ratio = abs(new) / abs(old)
            principal = current.principal * ratio
            collateral = min(self.collateral * ratio, self.collateral + change)
        return (
            NativePaperAllocation(
                kind="NATIVE_FLAT_POOL_V1",
                selected_leverage=current.selected_leverage,
                principal=principal,
            ),
            collateral,
        )

    def _execution_times(self, posted_utc_ns: int) -> CoreExecutionTimes | None:
        trade = self._active_trade
        if (
            self.model_version != _FM2_MODEL_VERSION
            or trade is None
            or trade.available_utc_ns is None
        ):
            return None
        return CoreExecutionTimes(trade.event_utc_ns, trade.available_utc_ns, posted_utc_ns)

    def _fill(
        self,
        row: CoreOrder,
        price: Decimal,
        quantity: Decimal,
        *,
        maker: bool,
        liquidation: bool = False,
        liquidation_provenance: tuple[LiquidationReason, LiquidationPriceSource] | None = None,
        gap_replay: bool = False,
    ) -> CoreOrder:
        _gap_flag(gap_replay, self.profile.capabilities.scope.book)
        with localcontext(_MATH):
            fee = self.margin_value(quantity, price) * (
                self.profile.liquidation_fee
                if liquidation
                else (self.profile.maker_fee if maker else self.profile.taker_fee)
            )
            signed = quantity if row.request.side is Side.BUY else -quantity
            new, entry, change = self._booking(signed, price, fee)
            realized = change + fee
            native = self._native_fill_allocation(new, price, change)
            self.quantity, self.entry_price = new, entry
            self.wallet += change
            self.collateral += change
            if native is not None:
                self.native_allocation, self.collateral = native
            fill_utc_ns = (
                self._now() if self._active_matched is None else self._active_matched.match_ns
            )
            fill = CoreFill(
                row.order_id,
                quantity,
                price,
                maker,
                fee,
                realized,
                fill_utc_ns,
                liquidation,
                model_version=self.model_version,
                liquidation_reason=(
                    None if liquidation_provenance is None else liquidation_provenance[0]
                ),
                liquidation_price_source=(
                    None if liquidation_provenance is None else liquidation_provenance[1]
                ),
                gap_replay=gap_replay,
                mark_state=self._observed_mark_state() if liquidation else None,
                execution_times=self._execution_times(fill_utc_ns),
            )
            self.fills.append(fill)
            self._audit_fill(fill)
            row = replace(
                row,
                fills=(*row.fills, fill),
                updated_ns=self._now()
                if self._active_matched is None
                else self._active_matched.match_ns,
                ownership=Ownership.EXCHANGE_LIQUIDATION if liquidation else row.ownership,
            )
            status = (
                OrderStatus.FILLED
                if row.executed_quantity == row.request.quantity
                else OrderStatus.PARTIALLY_FILLED
            )
            return replace(row, status=status)

    def _audit_fill(self, fill: CoreFill) -> None:
        matched, external = self._active_matched, self.profile.external_match
        if matched is not None:
            if external is None:
                raise ValueError("original matched policy required for matched audit")
            self.matched_fill_audits.append(
                CoreMatchedFillAudit(
                    order_id=fill.order_id,
                    fill_index=len(self.fills) - 1,
                    tier=external.tier,
                    profile=external.profile,
                    matched=matched,
                )
            )
            return
        policy, sequence = self.profile.maker_queue, self._book_sequence
        if policy is None:
            return
        if sequence is None:
            raise ValueError("FM2 fill requires its original book sequence")
        trade, queued = self._active_trade, self._active_queue_audit
        self.fill_audits.append(
            CoreFillAudit(
                order_id=fill.order_id,
                fill_index=len(self.fills) - 1,
                profile=policy.profile,
                source_event_ref=f"book:{sequence}" if trade is None else trade.source_event_ref,
                book_sequence=sequence,
                trade_sequence=None if trade is None else trade.sequence,
                price=fill.price,
                quantity=fill.quantity,
                ahead_before=_ZERO if queued is None else queued[0],
                ahead_after=_ZERO if queued is None else queued[1],
                reason=None if queued is None else queued[2],
                utc_ns=fill.utc_ns,
                execution_times=fill.execution_times,
            )
        )

    def _initial_refusal(self, row: CoreOrder, best: Decimal | None) -> CoreOrder | None:
        request, now = row.request, self._now()
        frame = self.frame
        if frame is None:
            return None
        with localcontext(_MATH):
            if not row.resting and best is not None:
                if (
                    request.tif is TimeInForce.GTX
                    and request.price is not None
                    and (
                        best <= request.price if request.side is Side.BUY else best >= request.price
                    )
                ):
                    return replace(
                        row, status=OrderStatus.REJECTED, rejection_code=-5022, updated_ns=now
                    )
                if (
                    request.order_type is OrderKind.MARKET
                    and not frame.mark_price * self.profile.percent_price_down
                    <= best
                    <= frame.mark_price * self.profile.percent_price_up
                ):
                    return replace(
                        row, status=OrderStatus.REJECTED, rejection_code=-4131, updated_ns=now
                    )
            if request.reduce_only and not self._reducible(request):
                return replace(
                    row, status=OrderStatus.EXPIRED, expiry_reason="REDUCE_ONLY", updated_ns=now
                )
        return None

    def _execution_plan(
        self, row: CoreOrder, proposed_plan: list[tuple[Decimal, Decimal, bool]] | None
    ) -> list[tuple[Decimal, Decimal, bool]]:
        if proposed_plan is None:
            return self._plan(row)
        with localcontext(_MATH):
            remaining = min(
                row.request.quantity - row.executed_quantity, self._reducible(row.request)
            )
            plan: list[tuple[Decimal, Decimal, bool]] = []
            for price, amount, maker in proposed_plan:
                selected = min(remaining, amount)
                if selected:
                    plan.append((price, selected, maker))
                    remaining -= selected
        return plan

    def _preflight_plan(
        self,
        request: OrderRequest,
        plan: list[tuple[Decimal, Decimal, bool]],
        *,
        exact_prices: bool = False,
    ) -> bool:
        """The original whole-plan financial check shared by all matching tiers."""
        with localcontext(_MATH):
            # Preflight the whole proposed fill before consuming liquidity or changing state.
            original = (
                self.quantity,
                self.entry_price,
                self.wallet,
                self.collateral,
                self.native_allocation,
            )
            valid = True
            try:
                for level_price, amount, maker in plan:
                    price = level_price
                    if not exact_prices and maker and request.price is not None:
                        price = request.price
                    fee = self.margin_value(amount, price) * (
                        self.profile.maker_fee if maker else self.profile.taker_fee
                    )
                    signed = amount if request.side is Side.BUY else -amount
                    before_quantity = self.quantity
                    new, entry, change = self._booking(signed, price, fee)
                    native = self._native_fill_allocation(new, price, change)
                    self.quantity, self.entry_price = new, entry
                    self.wallet += change
                    self.collateral += change
                    if native is not None:
                        self.native_allocation, self.collateral = native
                    size = (
                        self.notional(new, price)
                        if self.profile.brackets.basis is BracketBasis.NOTIONAL
                        else abs(new)
                    )
                    tier = next(
                        (
                            tier
                            for tier in self.profile.brackets.tiers
                            if tier.floor <= size < tier.cap
                        ),
                        None,
                    )
                    increases = (
                        before_quantity == 0
                        or before_quantity * new < 0
                        or new.copy_abs() > before_quantity.copy_abs()
                    )
                    if new and (
                        tier is None
                        or (
                            increases
                            and (
                                self.leverage > tier.max_leverage
                                or self.margin_value(new, price) / self.leverage > self.collateral
                                or self.wallet < 0
                            )
                        )
                    ):
                        valid = False
                        break
            finally:
                (
                    self.quantity,
                    self.entry_price,
                    self.wallet,
                    self.collateral,
                    self.native_allocation,
                ) = original
            return valid

    def _book_fills(
        self,
        row: CoreOrder,
        plan: list[tuple[Decimal, Decimal, bool]],
        *,
        exact_prices: bool = False,
        consume_budget: bool = False,
    ) -> CoreOrder:
        """Book preflighted fills through the one original fee/margin/PnL path."""
        with localcontext(_MATH):
            for level_price, amount, maker in plan:
                price = level_price
                if not exact_prices and maker and row.request.price is not None:
                    price = row.request.price
                row = self._fill(row, price, amount, maker=maker)
                if consume_budget:
                    self._budget[(row.request.side, level_price)] -= amount
        return row

    def _execute(
        self,
        row: CoreOrder,
        *,
        proposed_plan: list[tuple[Decimal, Decimal, bool]] | None = None,
    ) -> CoreOrder:
        frame = self.frame
        unselected = (
            self.native_allocation is not None and self.native_allocation.selected_leverage is None
        )
        if frame is None or unselected:
            return (
                replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-2019, updated_ns=self._now()
                )
                if unselected
                else row
            )
        request = row.request
        now = self._now()
        side = frame.asks if request.side is Side.BUY else frame.bids
        with localcontext(_MATH):
            best = side[0].price if side else None
            refusal = self._initial_refusal(row, best)
            if refusal is not None:
                return refusal
            plan = self._execution_plan(row, proposed_plan)
            available = sum((quantity for _, quantity, _ in plan), _ZERO)
            if (
                request.tif is TimeInForce.FOK
                and available != request.quantity - row.executed_quantity
            ):
                return replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-5021, updated_ns=now
                )
            valid = self._preflight_plan(request, plan)
            reference = request.price if request.price is not None else best
            if not valid or (
                reference is not None
                and self.notional(request.quantity, reference) < self.profile.minimum_notional
                and not request.reduce_only
            ):
                return replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-2019, updated_ns=now
                )
            row = self._book_fills(row, plan, consume_budget=proposed_plan is None)
            if row.status is not OrderStatus.FILLED and (
                request.order_type is OrderKind.MARKET
                or request.tif in {TimeInForce.IOC, TimeInForce.FOK}
            ):
                return replace(
                    row,
                    status=OrderStatus.EXPIRED,
                    expiry_reason="9"
                    if request.order_type is OrderKind.MARKET
                    else "IOC_REMAINDER",
                    updated_ns=now,
                )
            return replace(row, resting=True)

    def conditional(self, request: AlgoRequest) -> CoreAlgo:
        if self.profile.external_match is not None:
            raise ValueError("external matcher owns T0/T1 conditional selection")
        if type(request) is not AlgoRequest:
            raise TypeError("conditional requires its exact native request model")
        request = AlgoRequest.model_validate(request, strict=True)
        if (
            type(request) is not AlgoRequest
            or request.key != self.profile.key
            or request.scope != self.profile.capabilities.scope
        ):
            raise ValueError("conditional scope and instrument must match")
        if request.working_type is not WorkingType.MARK_PRICE:
            raise ValueError("the specified synthetic trigger is MARK_PRICE")
        caps = self.profile.capabilities
        if not caps.algo_params_verified or (
            request.close_position and caps.close_position_stop is not CapabilityStatus.VERIFIED
        ):
            raise ValueError(
                "conditional parameters and close-position capability must be verified"
            )
        if request.tif is TimeInForce.GTD and not caps.gtd:
            raise ValueError("conditional GTD is not supported by the supplied profile")
        if request.tif is TimeInForce.GTX and caps.post_only_tif is not TimeInForce.GTX:
            raise ValueError("conditional post-only is not supported by the supplied profile")
        if any(
            row.request.client_id == request.client_id and row.status is AlgoStatus.NEW
            for row in self.algos.values()
        ):
            # FakeBinance _place_algo: only a working conditional holds its client algo id.
            raise VenueRefusal(-4116, "duplicate conditional id never re-executes")
        row = CoreAlgo(
            self._identity("ALGO"),
            request,
            AlgoStatus.NEW,
            None,
            None,
            activated=False,
            updated_ns=self._now(),
            model_version=self.model_version,
        )
        self.algos[row.algo_id] = row
        self.advance()
        return self.algos[row.algo_id]

    def cancel_conditional(self, algo_id: str) -> CoreAlgo:
        row = self.algos[algo_id]
        if row.status is AlgoStatus.NEW:
            now = self._now()
            if now < self._last_time:
                raise ValueError("synthetic exchange time cannot move backwards")
            row = replace(row, status=AlgoStatus.CANCELED, updated_ns=now)
            self.algos[algo_id] = row
            self._last_time = now
        return row

    def refuse_when_triggered(self, algo_id: str) -> None:
        """Scripted fault: this working conditional is REJECTED when it triggers (no child)."""
        if self.algos[algo_id].status is not AlgoStatus.NEW:
            raise ValueError("only a working conditional can be refused at its trigger")
        self._trigger_refusals.add(algo_id)

    def _triggered(self, row: CoreAlgo, mark: Decimal) -> tuple[CoreAlgo, bool]:
        request = row.request
        buy = request.side is Side.BUY
        triggered = False
        with localcontext(_MATH):
            if request.algo_type is AlgoType.TRAILING_STOP_MARKET:
                activation = request.activation_price
                active = (
                    row.activated
                    or activation is None
                    or (mark <= activation if buy else mark >= activation)
                )
                if active:
                    extreme = (
                        mark
                        if row.extreme is None
                        else (min(row.extreme, mark) if buy else max(row.extreme, mark))
                    )
                    callback = request.callback_rate
                    if callback is None:
                        raise ValueError("trailing callback is required")
                    triggered = (
                        mark >= extreme * (1 + callback / 100)
                        if buy
                        else mark <= extreme * (1 - callback / 100)
                    )
                    row = replace(row, extreme=extreme, activated=True, updated_ns=self._now())
            elif request.trigger_price is not None:
                stop = request.algo_type in {AlgoType.STOP, AlgoType.STOP_MARKET}
                triggered = (
                    (mark >= request.trigger_price if buy else mark <= request.trigger_price)
                    if stop
                    else (mark <= request.trigger_price if buy else mark >= request.trigger_price)
                )
        return row, triggered

    def _triggers(self) -> None:
        if self.frame is None:
            return
        now, mark = self._now(), self.frame.mark_price
        for identity, original in tuple(self.algos.items()):
            request = original.request
            if original.status is not AlgoStatus.NEW:
                continue
            if (
                request.good_till_date_ms is not None
                and now // NS_PER_MS >= request.good_till_date_ms
            ):
                self.algos[identity] = replace(original, status=AlgoStatus.EXPIRED, updated_ns=now)
                continue
            row, triggered = self._triggered(original, mark)
            self.algos[identity] = row
            if not triggered:
                continue
            if request.price_protect:
                with localcontext(_MATH):
                    if (
                        abs(mark - self.frame.contract_price) / self.frame.contract_price
                        > self.profile.trigger_protect
                    ):
                        continue
            if identity in self._trigger_refusals:
                self._trigger_refusals.discard(identity)
                self.algos[identity] = replace(row, status=AlgoStatus.REJECTED, updated_ns=now)
                continue
            quantity = self.quantity.copy_abs() if request.close_position else request.quantity
            if quantity is None or not quantity:
                self.algos[identity] = replace(row, status=AlgoStatus.EXPIRED, updated_ns=now)
                continue
            limit = request.limit_price is not None
            try:
                child = OrderRequest(
                    scope=request.scope,
                    key=request.key,
                    dispatch_key=request.dispatch_key,
                    envelope=request.envelope,
                    client_id=request.client_id,
                    side=request.side,
                    stp=request.stp,
                    resp_type=request.resp_type,
                    order_type=OrderKind.LIMIT if limit else OrderKind.MARKET,
                    quantity=quantity,
                    price=request.limit_price,
                    tif=request.tif,
                    good_till_date_ms=request.good_till_date_ms,
                    reduce_only=True,
                )
                accepted = self.accept(child)
            except ValueError:
                # FakeBinance _activate: a refused child placement (its client id still in
                # use, a filter) leaves the conditional REJECTED; the frame still applies.
                self.algos[identity] = replace(row, status=AlgoStatus.REJECTED, updated_ns=now)
                continue
            self.algos[identity] = replace(
                row, status=AlgoStatus.TRIGGERED, child_order_id=accepted.order_id, updated_ns=now
            )

    def advance(self) -> None:
        now = self._now()
        if now < self._last_time:
            raise ValueError("synthetic exchange time cannot move backwards")
        self._last_time = now
        for identity, row in tuple(self.orders.items()):
            if row.status not in _ACTIVE:
                continue
            expiry = row.request.good_till_date_ms
            if expiry is not None and now // NS_PER_MS >= expiry:
                self.orders[identity] = replace(
                    row, status=OrderStatus.CANCELED, expiry_reason="GTD", updated_ns=now
                )
            elif row.ready_ns <= now and self.profile.external_match is None:
                self.orders[identity] = self._execute(row)
            self._sync_queue(self.orders[identity])

    def preflight_observation(
        self, frame: MarketFrame, *, book_sequence: int | None = None
    ) -> None:
        """Check original book input requirements before an owner advances its clock."""
        if self.frame is not None and frame.sequence <= self.frame.sequence:
            raise ValueError("book updates must advance; one update cannot refill its budget")
        if self.profile.maker_queue is not None:
            if book_sequence is None:
                raise ValueError("FM2 observation requires its original book sequence")
            _time(book_sequence)
            if book_sequence > MAX_INT64 or (
                self._book_sequence is not None and book_sequence <= self._book_sequence
            ):
                raise ValueError("FM2 original book sequence did not advance")
            with localcontext(_MATH):
                if any(
                    level.quantity % self.profile.quantity_step
                    for level in (*frame.bids, *frame.asks)
                ):
                    raise ValueError(
                        "FM2 displayed book quantity must follow the original native quantity step"
                    )

    def observe(self, frame: MarketFrame, *, book_sequence: int | None = None) -> None:
        if type(frame) is not MarketFrame or frame.utc_ns != self._now():
            raise ValueError("a frame must describe the injected clock's exact current instant")
        self.preflight_observation(frame, book_sequence=book_sequence)
        # A frame applies whole or not at all: a refusal while it is applied (a synthetic table
        # with no liquidation boundary) restores the previous frame, budget and every record.
        with self._atomic():
            self.frame = frame
            if self.profile.maker_queue is not None and book_sequence is not None:
                self._observe_queue_book(frame, book_sequence)
                self._book_sequence = book_sequence
            self._budget = {
                (side, row.price): row.quantity
                for side, levels in ((Side.BUY, frame.asks), (Side.SELL, frame.bids))
                for row in levels
            }
            self._check_liquidation()
            self._triggers()
            self.advance()

    @contextmanager
    def _atomic(self) -> Iterator[None]:
        scalars = (
            self.quantity,
            self.entry_price,
            self.wallet,
            self.collateral,
            self.leverage,
            self.frame,
            self._serial,
            self._last_time,
        )
        orders, algos = (self.orders.copy(), self.algos.copy())
        native_allocation = self.native_allocation
        fills, income = (self.fills[:], self.income[:])
        funding_ids, budget = (self._funding_ids.copy(), self._budget.copy())
        refusals = self._trigger_refusals.copy()
        queues, audits = self._maker_queues.copy(), self.fill_audits[:]
        matched_audits = self.matched_fill_audits[:]
        ended_audits, external_mark = self.matched_end_audits[:], self.external_mark
        source_sequences = self._book_sequence, self._trade_sequence
        committed = False
        try:
            yield
            committed = True
        finally:
            if not committed:
                (
                    self.quantity,
                    self.entry_price,
                    self.wallet,
                    self.collateral,
                    self.leverage,
                    self.frame,
                    self._serial,
                    self._last_time,
                ) = scalars
                self.native_allocation = native_allocation
                self.orders.clear()
                self.orders.update(orders)
                self.algos.clear()
                self.algos.update(algos)
                self.fills[:] = fills
                self.income[:] = income
                self._funding_ids.clear()
                self._funding_ids.update(funding_ids)
                self._budget = budget
                self._trigger_refusals.clear()
                self._trigger_refusals.update(refusals)
                self._maker_queues = queues
                self.fill_audits[:] = audits
                self.matched_fill_audits[:] = matched_audits
                self.matched_end_audits[:] = ended_audits
                self.external_mark = external_mark
                self._book_sequence, self._trade_sequence = source_sequences

    def _observed_mark_state(self) -> CoreMarkState | None:
        mark, frame = self.external_mark, self.frame
        return (
            mark
            if mark is not None and (frame is None or mark.applied_utc_ns >= frame.utc_ns)
            else None
        )

    def _observed_mark_price(self) -> Decimal | None:
        mark = self._observed_mark_state()
        if mark is not None:
            return mark.observation.mark_price
        return None if self.frame is None else self.frame.mark_price

    def _check_liquidation(self, *, funding: bool = False, gap_replay: bool = False) -> None:
        mark_price = self._observed_mark_price()
        if mark_price is None:
            return
        with localcontext(_MATH):
            if self.quantity and self.collateral + self.unrealized(mark_price) <= self.maintenance(
                mark_price
            ):
                boundary = self.liquidation_price()
                if boundary is not None:
                    # P5 section8: the computed boundary remains the normal price.
                    self._liquidate(
                        boundary,
                        reason="SYNTHETIC_COMPUTED_BOUNDARY",
                        price_source="COMPUTED_BOUNDARY",
                        gap_replay=gap_replay,
                    )
                elif funding:
                    # Explicit user expansion: funding insolvency with no positive
                    # boundary executes at the injected observed mark. It is an
                    # UNCALIBRATED synthetic bankruptcy, never exchange-verified.
                    self._liquidate(
                        mark_price,
                        reason="SYNTHETIC_FUNDING_BANKRUPTCY",
                        price_source="INJECTED_OBSERVED_MARK",
                        gap_replay=gap_replay,
                    )
                else:
                    raise ValueError(
                        "no positive liquidation boundary in the supplied synthetic table"
                    )

    def _liquidate(
        self,
        price: Decimal,
        *,
        reason: LiquidationReason,
        price_source: LiquidationPriceSource,
        gap_replay: bool = False,
    ) -> None:
        for identity in tuple(self.orders):
            self.cancel(identity)
        for identity in tuple(self.algos):
            self.cancel_conditional(identity)
        prefix = (
            "autoclose-PAPER-funding-bankruptcy-UNCALIBRATED"
            if reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
            else "autoclose-PAPER"
        )
        row = self._close_row(self.quantity.copy_abs(), prefix, Ownership.EXCHANGE_LIQUIDATION)
        self.orders[row.order_id] = self._fill(
            row,
            price,
            self.quantity.copy_abs(),
            maker=False,
            liquidation=True,
            liquidation_provenance=(reason, price_source),
            gap_replay=gap_replay,
        )

    def _close_row(self, quantity: Decimal, prefix: str, ownership: Ownership) -> CoreOrder:
        # The request is only a typed template (key, scope, dispatch data); the row is owned by
        # the exchange, so own_orders() and every client-id lookup never return it.
        source = next((row.request for row in reversed(tuple(self.orders.values()))), None)
        if source is None:
            raise ValueError("an open simulated position must have a recorded originating order")
        data = {name: getattr(source, name) for name in OrderRequest.model_fields}
        data.update(
            side=Side.SELL if self.quantity > 0 else Side.BUY,
            order_type=OrderKind.MARKET,
            quantity=quantity,
            price=None,
            tif=None,
            good_till_date_ms=None,
            reduce_only=True,
        )
        request = OrderRequest.model_validate(data, strict=True)
        identity = self._identity(prefix)
        return CoreOrder(
            identity,
            request,
            OrderStatus.NEW,
            (),
            self._now(),
            self._now(),
            resting=False,
            expiry_reason=None,
            rejection_code=None,
            ownership=ownership,
            model_version=self.model_version,
        )

    def delever(self, quantity: Decimal, price: Decimal, commission: Decimal) -> CoreOrder:
        """Explicit SIM ADL native fill: never approximate or invent an ADL event."""
        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:
            raise ValueError("ADL injection belongs only to the explicit virtual simulator")
        _money(quantity, positive=True)
        _money(price, positive=True)
        _money(commission)
        if (
            not self.quantity
            or quantity > self.quantity.copy_abs()
            or (self.inverse and quantity != quantity.to_integral_value())
        ):
            raise ValueError("ADL can only reduce an existing native position")
        with localcontext(_MATH):
            if quantity % self.profile.quantity_step:
                raise ValueError("ADL quantity must follow the explicit native step")
        row = self._close_row(quantity, "adl-SIM", Ownership.EXCHANGE_ADL)
        with localcontext(_MATH):
            signed = -quantity if self.quantity > 0 else quantity
            new, entry, change = self._booking(signed, price, commission)
            self.quantity, self.entry_price = new, entry
            self.wallet += change
            self.collateral += change
            fill = CoreFill(
                row.order_id,
                quantity,
                price,
                maker=False,
                commission=commission,
                realized_pnl=change + commission,
                utc_ns=self._now(),
                liquidation=False,
                adl=True,
                model_version=self.model_version,
            )
        self.fills.append(fill)
        self._audit_fill(fill)
        result = replace(
            row, status=OrderStatus.FILLED, fills=(fill,), ownership=Ownership.EXCHANGE_ADL
        )
        self.orders[row.order_id] = result
        return result

    @contextmanager
    def funding_transaction(self) -> Iterator[None]:
        """Atomic funding and its synthetic close, including caller native recording."""
        with self._atomic():
            yield

    def funding(
        self, transaction_id: str, rate: Decimal, *, utc_ns: int, gap_replay: bool = False
    ) -> CoreIncome:
        _gap_flag(gap_replay, self.profile.capabilities.scope.book)
        _money(rate)
        _time(utc_ns)
        if type(transaction_id) is not str or not transaction_id or utc_ns != self._now():
            raise ValueError("funding needs an explicit id at the injected current instant")
        if utc_ns < self._last_time:
            raise ValueError("synthetic exchange time cannot move backwards")
        if transaction_id in self._funding_ids:
            raise ValueError("a funding transaction cannot be booked twice")
        mark_price = self._observed_mark_price()
        if mark_price is None:
            raise ValueError("funding needs an explicit mark observation")
        with self.funding_transaction():
            self._last_time = utc_ns
            amount = self._funding_amount(self.quantity, mark_price, rate)
            return self._post_funding(transaction_id, amount, utc_ns, gap_replay=gap_replay)

    def _funding_amount(self, quantity: Decimal, mark_price: Decimal, rate: Decimal) -> Decimal:
        with localcontext(_MATH):
            signed_value = self.margin_value(quantity, mark_price) * (
                _ONE if quantity >= 0 else -_ONE
            )
            return -signed_value * rate

    def _post_funding(
        self,
        transaction_id: str,
        amount: Decimal,
        utc_ns: int,
        *,
        gap_replay: bool,
        settlement: CoreFundingSettlement | None = None,
    ) -> CoreIncome:
        with localcontext(_MATH):
            self.wallet += amount
            self.collateral += amount
        row = CoreIncome(
            transaction_id,
            amount,
            utc_ns,
            "FUNDING_FEE",
            model_version=self.model_version,
            mark_state=self._observed_mark_state(),
            fill_count_at_income=(
                len(self.fills) if self.model_version == _FM2_MODEL_VERSION else None
            ),
            funding_settlement=settlement,
        )
        self._funding_ids.add(transaction_id)
        self.income.append(row)
        self._check_liquidation(funding=True, gap_replay=gap_replay)
        return row

    def _funding_cut(
        self,
        source: CoreFundingSource,
        applied: CoreFundingAppliedCut,
        now: int,
        checkpoint: Callable[[], None],
    ) -> tuple[int, int]:
        window = source.policy.window(source.funding_ns)
        policy = self.profile.maker_queue or self.profile.external_match
        if source.policy.profile != "STRESS" or policy is None or policy.profile != "STRESS":
            raise ValueError("window funding uses the actual STRESS model; BASE uses funding")
        if source.key != self.profile.key or applied.key != self.profile.key:
            raise ValueError("funding source and native instrument must agree")
        if (
            applied.fill_count != len(self.fills)
            or applied.income_count != len(self.income)
            or applied.book_sequence != self._book_sequence
            or applied.trade_sequence != self._trade_sequence
        ):
            raise ValueError("funding source differs from the actual native financial prefix")
        if (
            applied.processed_ns > now
            or applied.processed_ns > self._last_time
            or applied.source_available_ns > applied.processed_ns
        ):
            raise FundingSourceUnavailableError(
                "funding needs the actual drained native financial prefix"
            )
        genesis = self._genesis_utc_ns
        if genesis is None or genesis > window.first_exposure_ns:
            raise FundingSourceUnavailableError("funding original position genesis is unavailable")
        if applied.processed_ns < window.last_exposure_ns or not funding_coverage_contains(
            applied.coverage,
            self.profile.key,
            genesis,
            window.last_exposure_ns + 1,
            applied.processed_ns,
            checkpoint=checkpoint,
        ):
            raise FundingSourceUnavailableError(
                "funding window source coverage and application are unavailable"
            )
        return window.first_exposure_ns, window.last_exposure_ns

    def funding_exposure(
        self,
        source: CoreFundingSource,
        applied: CoreFundingAppliedCut,
        *,
        checkpoint: Callable[[], None],
    ) -> CoreFundingExposure:
        """Read MAX quantity per direction from the same complete owned fill history."""
        checkpoint()
        first, last = self._funding_cut(source, applied, applied.processed_ns, checkpoint)
        quantity, long_max, short_max = _ZERO, _ZERO, _ZERO
        long_prefixes: list[int] = []
        short_prefixes: list[int] = []
        phase = 0
        after_window = 2
        with localcontext(_MATH):
            for index, fill in enumerate(self.fills):
                checkpoint()
                timing = fill.execution_times
                order = self.orders.get(fill.order_id)
                if (
                    timing is None
                    or order is None
                    or (
                        timing.event_utc_ns < (self._genesis_utc_ns or 0)
                        or timing.event_utc_ns > timing.available_utc_ns
                        or timing.available_utc_ns > applied.processed_ns
                        or timing.posted_utc_ns > applied.processed_ns
                        or timing.posted_utc_ns != fill.utc_ns
                        or timing.event_utc_ns < order.ready_ns
                    )
                ):
                    raise FundingSourceUnavailableError(
                        "funding original fill economic/availability facts are unavailable"
                    )
                event_ns = timing.event_utc_ns
                current_phase = 0 if event_ns < first else 1 if event_ns <= last else after_window
                if current_phase < phase:
                    raise FundingSourceUnavailableError(
                        "funding original economic window order is ambiguous"
                    )
                if current_phase == 1 or (phase == 0 and current_phase == after_window):
                    long_max, long_prefixes = self._funding_peak(
                        quantity, index, long_max, long_prefixes
                    )
                    short_max, short_prefixes = self._funding_peak(
                        -quantity, index, short_max, short_prefixes
                    )
                phase = current_phase
                signed = (
                    fill.quantity if order.request.side is Side.BUY else fill.quantity.copy_negate()
                )
                quantity += signed
                if phase == 1:
                    long_max, long_prefixes = self._funding_peak(
                        quantity, index + 1, long_max, long_prefixes
                    )
                    short_max, short_prefixes = self._funding_peak(
                        -quantity, index + 1, short_max, short_prefixes
                    )
            if quantity != self.quantity:
                raise FundingSourceUnavailableError(
                    "funding complete original quantity history is unavailable"
                )
            if phase == 0:
                long_max, long_prefixes = self._funding_peak(
                    quantity, len(self.fills), long_max, long_prefixes
                )
                short_max, short_prefixes = self._funding_peak(
                    -quantity, len(self.fills), short_max, short_prefixes
                )
        return CoreFundingExposure(
            first_ns=first,
            last_ns=last,
            long_max=long_max,
            short_max=short_max,
            long_max_fill_prefixes=tuple(long_prefixes),
            short_max_fill_prefixes=tuple(short_prefixes),
            fill_count=len(self.fills),
        )

    @staticmethod
    def _funding_peak(
        quantity: Decimal, prefix: int, maximum: Decimal, prefixes: list[int]
    ) -> tuple[Decimal, list[int]]:
        if quantity > maximum:
            return quantity, [prefix]
        if quantity > 0 and quantity == maximum and (not prefixes or prefixes[-1] != prefix):
            prefixes.append(prefix)
        return maximum, prefixes

    def _funding_rate(
        self, source: CoreFundingSource, now: int, checkpoint: Callable[[], None]
    ) -> Decimal | None:
        if source.rate_available_ns > now:
            raise FundingSourceUnavailableError("funding original rate is not yet available")
        if source.history_rate is not None:
            return None
        history = source.gap_history
        first = max(0, source.funding_ns - 30 * 86_400 * 1_000_000_000)
        if history is None or not funding_coverage_contains(
            history.coverage, self.profile.key, first, source.funding_ns, now, checkpoint=checkpoint
        ):
            raise FundingSourceUnavailableError(
                "funding gap lacks actual trailing thirty-day coverage"
            )
        rates = []
        for row in history.rows:
            checkpoint()
            if not first <= row.funding_ns < source.funding_ns or row.available_ns > now:
                raise FundingSourceUnavailableError(
                    "funding gap history contains unavailable or out-of-window rows"
                )
            rates.append(row.rate.copy_abs())
        if not rates:
            raise FundingSourceUnavailableError("funding gap maximum is unavailable")
        return max(rates)

    def funding_window(
        self,
        source: CoreFundingSource,
        applied: CoreFundingAppliedCut,
        *,
        checkpoint: Callable[[], None],
        gap_replay: bool = False,
    ) -> CoreIncome:
        """Post one adverse STRESS event after its original source/application cut.

        The original rate/mark and economic time are retained separately from the
        actual native posting clock. BASE remains on the unchanged funding port.
        No future endpoint, archive EOF or caller completeness flag closes a cut.
        """
        _gap_flag(gap_replay, self.profile.capabilities.scope.book)
        now = self._now()
        if now < self._last_time:
            raise ValueError("synthetic exchange time cannot move backwards")
        if source.transaction_id in self._funding_ids:
            raise ValueError("a funding transaction cannot be booked twice")
        for previous in self.income:
            checkpoint()
            original = previous.funding_settlement
            event_ns = previous.utc_ns if original is None else original.source.funding_ns
            if event_ns == source.funding_ns:
                raise ValueError("an original funding event cannot be booked twice")
        exposure = self.funding_exposure(source, applied, checkpoint=checkpoint)
        self._funding_cut(source, applied, now, checkpoint)
        mark = source.mark_price
        if (
            mark is None
            or source.mark_event_ns is None
            or source.mark_available_ns is None
            or (
                source.mark_source is None
                or source.mark_source_ref is None
                or source.mark_available_ns > now
                or mark <= 0
            )
        ):
            raise FundingSourceUnavailableError("funding original historical mark is unavailable")
        if source.mark_source == "HISTORY_ROW":
            valid_mark = source.mark_event_ns == source.funding_ns
        else:
            valid_mark = (
                source.mark_event_ns <= source.funding_ns < source.mark_event_ns + 60_000_000_000
            )
        if not valid_mark:
            raise FundingSourceUnavailableError(
                "funding original mark source time does not cover the event"
            )
        maximum = self._funding_rate(source, now, checkpoint)
        long_rate = source.policy.rate_for(Side.BUY, source.history_rate, gap_max_abs_rate=maximum)
        short_rate = source.policy.rate_for(
            Side.SELL, source.history_rate, gap_max_abs_rate=maximum
        )
        if long_rate.effective_rate is None or short_rate.effective_rate is None:
            raise FundingSourceUnavailableError("funding effective original rate is unavailable")
        long_amount = self._funding_amount(exposure.long_max, mark, long_rate.effective_rate)
        short_amount = self._funding_amount(
            exposure.short_max.copy_negate(), mark, short_rate.effective_rate
        )
        with localcontext(_MATH):
            amount = long_amount + short_amount
        settlement = CoreFundingSettlement(
            source=booked_funding_source(source, gap_max_abs_rate=maximum),
            applied=applied,
            exposure=exposure,
            long_rate=long_rate.effective_rate,
            short_rate=short_rate.effective_rate,
            long_amount=long_amount,
            short_amount=short_amount,
        )
        checkpoint()
        with self.funding_transaction():
            self._last_time = now
            return self._post_funding(
                source.transaction_id, amount, now, gap_replay=gap_replay, settlement=settlement
            )

    def export_state(self) -> CoreSnapshot:
        """Own every mutable container/model before returning a native immutable state."""
        return CoreSnapshot(
            self.profile,
            self.wallet,
            self.collateral,
            self.leverage,
            self.quantity,
            self.entry_price,
            self.frame,
            tuple(self.orders.values()),
            tuple(self.algos.values()),
            tuple(self.fills),
            tuple(self.income),
            tuple(
                (side, price, quantity)
                for (side, price), quantity in sorted(
                    self._budget.items(), key=lambda item: (item[0][0].value, item[0][1])
                )
            ),
            tuple(sorted(self._funding_ids)),
            self._serial,
            self._last_time,
            self.native_allocation,
            tuple(
                CoreMakerQueue(identity, state) for identity, state in self._maker_queues.items()
            ),
            tuple(self.fill_audits),
            self._book_sequence,
            self._trade_sequence,
            tuple(self.matched_fill_audits),
            tuple(self.matched_end_audits),
            self.external_mark,
            self._genesis_utc_ns,
        ).detached()

    @classmethod
    def restore_snapshot(
        cls,
        snapshot: CoreSnapshot,
        clock: Clock,
        *,
        initial_wallet: Decimal,
        initial_collateral: Decimal,
        initial_leverage: int,
    ) -> Self:
        """Restore validated complete state using explicit original genesis allocation."""
        if type(snapshot) is not CoreSnapshot:
            raise TypeError("exact complete CoreSnapshot required")
        owned = snapshot.detached()
        if clock.now_utc_ns() < owned.last_time_ns:
            raise ValueError("restoration cannot move the engine chronology backwards")
        core = cls(
            owned.profile,
            clock,
            wallet=initial_wallet,
            isolated_collateral=initial_collateral,
            leverage=initial_leverage,
            native_flat_pool=owned.native_allocation is not None,
        )
        core.native_allocation = owned.native_allocation
        core.wallet, core.collateral, core.leverage = owned.wallet, owned.collateral, owned.leverage
        core.quantity, core.entry_price, core.frame = owned.quantity, owned.entry_price, owned.frame
        core.orders = {row.order_id: row for row in owned.orders}
        core.algos = {row.algo_id: row for row in owned.algos}
        core.fills, core.income = list(owned.fills), list(owned.income)
        core._budget = {(side, price): quantity for side, price, quantity in owned.budget}
        core._funding_ids = set(owned.funding_ids)
        core._serial, core._last_time = owned.serial, owned.last_time_ns
        core._maker_queues = {row.order_id: row.state for row in owned.maker_queues}
        core.matched_fill_audits = list(owned.matched_fill_audits)
        core.matched_end_audits = list(owned.matched_end_audits)
        core.external_mark = owned.external_mark
        core._genesis_utc_ns = owned.genesis_utc_ns
        core.fill_audits = list(owned.fill_audits)
        core._book_sequence, core._trade_sequence = owned.book_sequence, owned.trade_sequence
        return core

    def observe_matched_mark(self, observation: CoreMarkObservation) -> bool:
        """Consume an admitted original T0/T1 mark when actually available.

        Liquidation and funding reuse the original financial methods. A mark
        cannot create liquidity, a conditional order, a source receipt or an
        earlier financial fill time: the financial cut uses the injected
        consumption clock and retains the separate original event/availability.
        """
        if self.profile.external_match is None:
            raise ValueError("book-free mark input requires isolated T0/T1 policy")
        if type(observation) is not CoreMarkObservation:
            raise TypeError("original typed mark observation required")
        if observation.key != self.profile.key:
            raise ValueError("original mark instrument differs from the engine")
        previous = self.external_mark
        if previous is not None:
            old = previous.observation
            if old.source_event_ref == observation.source_event_ref:
                if old != observation:
                    raise ValueError("mark identity changed its original input")
                return False
            if (
                observation.event_utc_ns < old.event_utc_ns
                or observation.available_utc_ns < old.available_utc_ns
                or (
                    observation.source_sequence is not None
                    and old.source_sequence is not None
                    and observation.source_sequence <= old.source_sequence
                )
            ):
                raise ValueError("original mark chronology cannot move backwards")
        now = self._now()
        if now < self._last_time or observation.available_utc_ns > now:
            raise ValueError("original mark is not yet available on the injected replay clock")
        with self._atomic():
            self.external_mark = CoreMarkState(observation, now)
            self._last_time = now
            self._check_liquidation()
            self.advance()
        return True

    def observe_mark(self, frame: MarketFrame) -> None:
        """Advance actual mark/contract observations without renewing the same book."""
        previous = self.frame
        if (
            type(frame) is not MarketFrame
            or previous is None
            or frame.bids != previous.bids
            or frame.asks != previous.asks
            or frame.sequence <= previous.sequence
            or frame.utc_ns != self._now()
        ):
            raise ValueError("mark-only update must preserve book and advance current chronology")
        # As observe: a mark-only update applies whole or not at all.
        with self._atomic():
            self.frame = frame
            self._check_liquidation()
            self._triggers()
            self.advance()
