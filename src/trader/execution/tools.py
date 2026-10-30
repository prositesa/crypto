"""P5 E14 execution tools: post-only GTX with its TTL, IOC/FOK, the capped IOC, TWAP and failover.

The tools order and check; they add no authority. Prices, time-in-force and the TWAP schedule
come from trader_domain.exec_plan (plan_dispatch, cap_price, twap_schedule, slice_request), every
write goes through the E11 dispatcher (trader.execution.dispatch: TX1, the exclusive TX2 CAS,
then one token-first write), and every answer is settled by the E2 machine and the OMS ports.
Nothing here signs, opens a connection or retries a write.

- GTX: exec_plan keeps a GTX a GTX (never coerced to a taker TIF) and sets its TTL cancel time.
  A would-take reject (-5022) is a terminal no-fill: ``entry_result`` is NO_FILL and releases
  the whole quantity; no tool re-sends it, as a taker or otherwise.
- IOC: the remainder is EXPIRED and the partial fill is kept (PARTIAL_KEPT). FOK: a no-fill
  (-5021) is terminal (NO_FILL).
- Maximum slippage: a risk-increasing entry or ADD is a marketable LIMIT IOC (MARKET is always a
  capped IOC on LIVE and PAPER, so paper measures what live does; there is no switch). The cap is
  exec_plan's reference x (1 +/- bps / 10^4), clipped inside PERCENT_PRICE and marketTakeBound.
  ``check_entry_cap`` re-checks every entry request before it is stored and refuses
  NTC.EXCESSIVE_SLIPPAGE when its price or the best opposite price is beyond the cap. The cap
  never applies to reduce-only, protective or emergency closes (``cap_applies``).
- TWAP (books in exec.twap.books only; LIVE is refused by construction): ``plan_twap`` slices a
  capped IOC entry whose quantity exceeds exec.twap.depth_fraction_trigger of the visible depth
  inside the cap; ``TwapRunner`` sends each slice under its own dispatch key (the slice index is
  in the cid hash) after a RiskGate recheck, at min(planned, recheck-approved remainder, unsent
  approved remainder), waits for protection to cover the filled quantity before the next slice,
  and ends the schedule on a gate close, STOP LIVE, a kill trip, an unresolved slice or a restart.
  A restart never re-slices: any stored slice row of the intent ends the run (``restore_twap``).
- Connection failover (REST only; the spare connection is the safe box's): a write in flight on
  a failed connection is INDETERMINATE and is resolved by a query of its client id
  (``FailoverResolver``); a new connection never carries the same client id again. There is no
  alternative host and no WebSocket API order entry (BX-ENV-06).
"""

import asyncio
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, localcontext
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol

from trader.execution.dispatch import (
    AcceptanceBounds,
    DispatchBindingError,
    DispatchObservation,
    DispatchStage,
    dispatch,
    send_window,
)
from trader.execution.engine import (
    ClockUncertainty,
    ExecJournal,
    ExecStatus,
    ExecTiming,
    ExecutionReport,
    OrderAcknowledger,
    OrderRecords,
    OutcomePublisher,
    PlanInputs,
    acceptance_bounds,
    request_id,
    stored_horizon_ns,
)
from trader_domain.binance_write import WriteBuildError, build_write_request, frame_sha256
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import (
    DispatchPlan,
    PlanFacts,
    Refusal,
    TwapSlice,
    cap_price,
    plan_dispatch,
    slice_request,
    twap_schedule,
)
from trader_domain.guard_wire import GateEffect, encode
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import DepthLevel, InstrumentRiskSpec
from trader_domain.risk_intent import OrderKind, RiskBook, TimeInForce
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    Tif,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_ports import VenueReads, VenueWrites
from trader_domain.venue_write_binding import WriteOperation, WriteRow

if TYPE_CHECKING:
    from trader_domain.venues import InstrumentKey

NS_PER_SECOND: Final = 1_000_000_000
_MATH: Final = Context(prec=180)
POST_ONLY_WOULD_TAKE: Final = -5022
"""Binance: a GTX that would take liquidity is rejected (P5 E14; PaperVenue mirrors it)."""
FOK_NOT_FILLED: Final = -5021
"""Binance: a FOK that cannot fill completely is rejected."""
MARKET_AS_CAPPED_IOC: Final = True
"""P5 E14 and si-design 6.A: the gate refuses a MARKET risk-increasing order, so a MARKET entry
is always planned as a capped LIMIT IOC on LIVE and PAPER. A fixed invariant, not a key."""
TWAP_BOOKS_ALLOWED: Final = frozenset({RiskBook.SIMULATION, RiskBook.PAPER})
"""C-26: TWAP is built and tested now, for the SIMULATION and PAPER books only."""
_TERMINAL_NATIVE: Final = frozenset(
    {
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.EXPIRED,
        OrderStatus.EXPIRED_IN_MATCH,
        OrderStatus.REJECTED,
    }
)
_OUTCOME_STATES: Final = frozenset(
    {OrderState.REJECTED, OrderState.CANCELED, OrderState.EXPIRED, OrderState.UNKNOWN}
)
_UNRESOLVED_STATES: Final = frozenset(
    {
        None,
        OrderState.CREATED,
        OrderState.SENT,
        OrderState.ACCEPTED_PENDING,
        OrderState.UNKNOWN,
        OrderState.ABSENT,
    }
)


class ToolError(ValueError):
    """A composition or native-data fault of a tool; never a venue outcome or an authority."""


# --- configuration -------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ToolConfig:
    """The service's values of the PHASE_5_TOOL_KEYS (exec.twap.*), no defaults here.

    The slippage caps are not here: exec.entry.max_slippage_bps.<family> are his class-H numbers
    held by the safe box (CeilingView) and reach a plan as PlanFacts.max_slippage_bps.
    """

    twap_books: frozenset[RiskBook]
    depth_fraction_trigger: Decimal
    max_slices: int
    interval_s: int

    def __post_init__(self) -> None:
        books = self.twap_books
        if (
            type(books) is not frozenset
            or any(type(book) is not RiskBook for book in books)
            or not books <= TWAP_BOOKS_ALLOWED
        ):
            # Never the LIVE book (P5 E14 "Must not").
            raise ToolError("E14_TWAP_BOOK_REFUSED")
        fraction = self.depth_fraction_trigger
        if type(fraction) is not Decimal or not fraction.is_finite() or not 0 < fraction <= 1:
            raise ToolError("E14_TWAP_TRIGGER_REFUSED")
        for value in (self.max_slices, self.interval_s):
            if type(value) is not int or value < 1:
                raise ToolError("E14_TWAP_SCHEDULE_REFUSED")

    @property
    def interval_ns(self) -> int:
        return self.interval_s * NS_PER_SECOND


# --- the maximum-slippage cap --------------------------------------------------------------
def cap_applies(request: OrderRequest | AlgoRequest | CancelRequest) -> bool:
    """True only for a risk-increasing PRIMARY entry or ADD order.

    Reduce-only, protective (algo) and emergency closes are never capped (C-27): a close in a
    thin book must still complete.
    """
    return (
        type(request) is OrderRequest
        and not request.reduce_only
        and request.dispatch_key.purpose is DispatchPurpose.PRIMARY
        and request.envelope is not None
        and request.envelope.effect is GateEffect.RISK_INCREASING
    )


def _band(spec: InstrumentRiskSpec, mark: Decimal) -> tuple[Decimal, Decimal]:
    lower = Decimal(0) if spec.percent_price_down is None else mark * spec.percent_price_down
    upper = Decimal("Infinity") if spec.percent_price_up is None else mark * spec.percent_price_up
    if spec.market_take_bound is not None:
        lower = max(lower, mark * (1 - spec.market_take_bound))
        upper = min(upper, mark * (1 + spec.market_take_bound))
    return lower, upper


def check_entry_cap(
    request: OrderRequest, spec: InstrumentRiskSpec, facts: PlanFacts
) -> Refusal | None:
    """Refuse an entry IOC/FOK priced beyond its cap, or whose market is already beyond it.

    None for every request the cap does not apply to, and for a resting GTX/GTD entry (priced
    better than the market, so not price-banded; the venue's PERCENT_PRICE bounds it).
    """
    if type(request) is not OrderRequest or type(facts) is not PlanFacts:
        raise ToolError("E14_CAP_INPUT_REFUSED")
    if not cap_applies(request):
        return None
    if request.order_type is not OrderKind.LIMIT or request.price is None:
        # MARKET_AS_CAPPED_IOC: an uncapped MARKET entry never leaves core.
        return Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    if request.tif not in {Tif.IOC, Tif.FOK}:
        return None
    cap = cap_price(request.side, facts.reference_price, facts.max_slippage_bps, spec)
    lower, upper = _band(spec, facts.mark_price)
    price, best = request.price, facts.best_opposite
    if request.side is Side.BUY:
        beyond = price > cap or price > upper or best > cap
    else:
        beyond = price < cap or price < lower or best < cap
    return Refusal(RiskCode.EXCESSIVE_SLIPPAGE) if beyond else None


# --- GTX, IOC and FOK results --------------------------------------------------------------
class EntryResultKind(StrEnum):
    FILLED = "FILLED"
    PARTIAL_KEPT = "PARTIAL_KEPT"
    NO_FILL = "NO_FILL"
    RESTING = "RESTING"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True, slots=True)
class EntryResult:
    """What one entry order came to. ``released`` is the unfilled quantity whose reservation is
    released; ``cancel_due_mono_ns`` is a resting GTX's TTL cancel time. No result ever carries
    a follow-up request: a terminal entry is never re-sent."""

    kind: EntryResultKind
    filled: Decimal
    released: Decimal
    cancel_due_mono_ns: int | None = None


def entry_result(  # noqa: PLR0911 - one return per TIF outcome
    request: OrderRequest, order: OrderRecord, *, cancel_due_mono_ns: int | None
) -> EntryResult:
    """Classify one entry order's committed state by its time-in-force (P5 E14).

    A REJECTED entry with no fill is a terminal no-fill whatever the TIF: a GTX would-take
    (-5022) or a FOK no-fill (-5021) releases the whole quantity and is never re-sent; a GTX is
    never retried as a taker.
    """
    if type(request) is not OrderRequest or type(order) is not OrderRecord:
        raise ToolError("E14_RESULT_INPUT_REFUSED")
    if order.client_id != request.client_id or order.quantity != request.quantity:
        raise ToolError("E14_RESULT_BINDING_REFUSED")
    filled, state, tif = order.cumulative_quantity, order.state, request.tif
    unfilled = request.quantity - filled
    if state in _UNRESOLVED_STATES:
        return EntryResult(EntryResultKind.UNRESOLVED, filled, Decimal(0))
    if state is OrderState.FILLED:
        return EntryResult(EntryResultKind.FILLED, filled, Decimal(0))
    if state is OrderState.REJECTED:
        if filled != 0:
            return EntryResult(EntryResultKind.UNRESOLVED, filled, Decimal(0))
        return EntryResult(EntryResultKind.NO_FILL, filled, request.quantity)
    if state in {OrderState.EXPIRED, OrderState.CANCELED}:
        if tif is Tif.FOK and filled not in {Decimal(0), request.quantity}:
            # FOK is all or nothing: a partial FOK is an incident, never a kept partial.
            return EntryResult(EntryResultKind.UNRESOLVED, filled, Decimal(0))
        kind = EntryResultKind.PARTIAL_KEPT if filled > 0 else EntryResultKind.NO_FILL
        return EntryResult(kind, filled, unfilled)
    # ACKED or PARTIALLY_FILLED: only a resting entry may rest.
    if tif in {Tif.IOC, Tif.FOK}:
        return EntryResult(EntryResultKind.UNRESOLVED, filled, Decimal(0))
    due = cancel_due_mono_ns if tif is Tif.GTX else None
    return EntryResult(EntryResultKind.RESTING, filled, Decimal(0), due)


def ttl_due(plan: DispatchPlan, now_mono_ns: int) -> bool:
    """True once a resting GTX entry's exec.entry.gtx_ttl_s has passed (cancel it by id)."""
    if type(plan) is not DispatchPlan or type(now_mono_ns) is not int or now_mono_ns < 0:
        raise ToolError("E14_TTL_INPUT_REFUSED")
    due = plan.entry_cancel_due_mono_ns
    return plan.request.tif is Tif.GTX and due is not None and now_mono_ns >= due


# --- TWAP ----------------------------------------------------------------------------------
def _inside(side: Side, price: Decimal, limit: Decimal) -> bool:
    return price <= limit if side is Side.BUY else price >= limit


def plan_twap(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
    depth: tuple[DepthLevel, ...],
    config: ToolConfig,
) -> tuple[TwapSlice, ...] | Refusal | None:
    """The TWAP schedule of one approved entry, or None when the ExecEngine sends it whole.

    None: the book is not in exec.twap.books, the entry is not a capped IOC (a FOK is all or
    nothing, a resting entry is not sliced), or the approved quantity is at most
    exec.twap.depth_fraction_trigger of the visible depth inside the cap (base quantity, the
    unit exec_plan's twap_schedule slices in). The cap is the planned slice-0 price.
    """
    if type(config) is not ToolConfig:
        raise ToolError("E14_TOOL_CONFIG_REFUSED")
    if approved.book not in config.twap_books or not (
        approved.order_kind is OrderKind.MARKET or approved.time_in_force is TimeInForce.IOC
    ):
        return None
    planned = plan_dispatch(approved, spec, facts)
    if isinstance(planned, Refusal):
        return planned
    price = planned.request.price
    if price is None or type(depth) is not tuple:
        return Refusal(RiskCode.CALC_FAILURE)
    inside = tuple(level for level in depth if _inside(approved.side, level[0], price))
    with localcontext(_MATH):
        visible = sum((quantity for _, quantity in inside), Decimal(0))
        share = visible * config.depth_fraction_trigger
        if approved.quantity <= share:
            return None
        per_slice = (share / spec.step).to_integral_value(rounding=ROUND_FLOOR) * spec.step
        if per_slice <= 0:
            return Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
        needed = (approved.quantity / per_slice).to_integral_value(rounding=ROUND_CEILING)
    count = min(config.max_slices, int(needed))
    keys = tuple(
        DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, index) for index in range(count)
    )
    return twap_schedule(
        approved,
        inside,
        keys,
        now_mono_ns=facts.now_mono_ns,
        interval_ns=config.interval_ns,
        max_slices=config.max_slices,
        depth_fraction_trigger=config.depth_fraction_trigger,
    )


class TwapEnd(StrEnum):
    COMPLETED = "COMPLETED"
    GATE_CLOSED = "GATE_CLOSED"
    STOP_LIVE = "STOP_LIVE"
    KILL_TRIP = "KILL_TRIP"
    RESTART = "RESTART"
    REFUSED = "REFUSED"
    UNRESOLVED = "UNRESOLVED"
    UNPROTECTED = "UNPROTECTED"


@dataclass(frozen=True, slots=True)
class TwapRun:
    """One schedule's progress. ``sent`` lists every slice whose bytes may have left (a stored
    row that left CREATED); its sum never exceeds ``approved_quantity``."""

    intent_id: str
    approved_quantity: Decimal
    slices: tuple[TwapSlice, ...]
    sent: tuple[tuple[DispatchKey, Decimal], ...] = ()
    filled: Decimal = Decimal(0)
    end: TwapEnd | None = None
    code: RiskCode | None = None

    def __post_init__(self) -> None:
        if self.sent_quantity > self.approved_quantity:
            raise ToolError("E14_TWAP_ABOVE_APPROVAL")

    @property
    def sent_quantity(self) -> Decimal:
        return sum((quantity for _, quantity in self.sent), Decimal(0))


def slice_quantity(run: TwapRun, planned: TwapSlice, rechecked: Decimal) -> Decimal:
    """min(planned, recheck-approved remainder, unsent approved remainder), never negative.

    The recheck can only shrink a slice: a larger rechecked quantity is clipped to the original
    approval (no tool raises quantity).
    """
    if type(rechecked) is not Decimal or not rechecked.is_finite() or rechecked < 0:
        raise ToolError("E14_RECHECK_QUANTITY_REFUSED")
    remainder = min(rechecked, run.approved_quantity) - run.sent_quantity
    return max(Decimal(0), min(planned.quantity, remainder))


def restore_twap(journal: ExecJournal, approved: ApprovedOrderIntent) -> TwapRun | None:
    """After a restart: the stored slice rows of this intent end the schedule (RESTART).

    None when the intent has no PRIMARY row. The rest is never re-sliced from the original
    quantity; the stored rows are the engine's restart scan's (O2 or reconciliation).
    """
    rows: list[tuple[DispatchKey, Decimal]] = []
    for key in journal.load_keys():
        if key.intent_id != approved.intent_id or key.purpose is not DispatchPurpose.PRIMARY:
            continue
        record = journal.record(key)
        if type(record) is not DispatchRecord or record.quantity is None:
            raise ToolError("E14_TWAP_ROW_REFUSED")
        rows.append((key, record.quantity))
    if not rows:
        return None
    rows.sort(key=lambda row: row[0].slice)
    return TwapRun(approved.intent_id, approved.quantity, (), tuple(rows), end=TwapEnd.RESTART)


class SliceGate(Protocol):
    async def recheck(self, approved: ApprovedOrderIntent) -> ApprovedOrderIntent | RiskCode:
        """RiskGate.recheck before each slice: the current approval, or the refusal."""
        ...


class TwapControl(Protocol):
    def stop_reason(self) -> TwapEnd | None:
        """GATE_CLOSED, STOP_LIVE or KILL_TRIP once any is in force, else None."""
        ...


class Waiter(Protocol):
    async def until(self, mono_ns: int) -> None:
        """Return at or after ``mono_ns`` on the injected clock (the bus Timers)."""
        ...


class SliceFills(Protocol):
    async def settled_fill(self, record: DispatchRecord, *, deadline_ns: int) -> Decimal | None:
        """The slice order's final executed quantity, or None while it is not terminal."""
        ...


class SliceProtection(Protocol):
    async def cover(self, approved: ApprovedOrderIntent, filled: Decimal) -> bool:
        """True once protection covers ``filled`` (E12); False ends the schedule."""
        ...


class SliceSender(Protocol):
    async def dispatch_slice(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        *,
        deadline_ns: int,
    ) -> ExecutionReport: ...


class TwapRunner:
    """Runs one TWAP schedule; never sends a slice twice and never more than the approval."""

    def __init__(  # noqa: PLR0913 - every port is an explicit composition input
        self,
        *,
        clock: Clock,
        journal: ExecJournal,
        sender: SliceSender,
        gate: SliceGate,
        control: TwapControl,
        waiter: Waiter,
        fills: SliceFills,
        protection: SliceProtection,
        config: ToolConfig,
    ) -> None:
        if type(config) is not ToolConfig:
            raise ToolError("E14_TOOL_CONFIG_REFUSED")
        self._clock = clock
        self._journal = journal
        self._sender = sender
        self._gate = gate
        self._control = control
        self._waiter = waiter
        self._fills = fills
        self._protection = protection
        self._config = config

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ToolError("E14_CLOCK_REFUSED")
        return value

    async def run(
        self, approved: ApprovedOrderIntent, slices: tuple[TwapSlice, ...], *, handoff_ns: int
    ) -> TwapRun:
        """Send the schedule slice by slice; ``handoff_ns`` is each slice's handoff budget."""
        if (
            type(approved) is not ApprovedOrderIntent
            or approved.book not in self._config.twap_books
        ):
            raise ToolError("E14_TWAP_BOOK_REFUSED")
        if type(handoff_ns) is not int or handoff_ns <= 0 or type(slices) is not tuple:
            raise ToolError("E14_TWAP_INPUT_REFUSED")
        if any(
            type(item) is not TwapSlice
            or item.key != DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, index)
            for index, item in enumerate(slices)
        ):
            raise ToolError("E14_TWAP_SLICE_KEYS_REFUSED")
        restored = restore_twap(self._journal, approved)
        if restored is not None:
            # A stored row means a run began before: never re-slice (CP-T, M5-92).
            return restored
        run = TwapRun(approved.intent_id, approved.quantity, slices)
        current = approved
        for planned in slices:
            stop = self._control.stop_reason()
            if stop is None:
                await self._waiter.until(planned.due_mono_ns)
                stop = self._control.stop_reason()
            if stop is not None:
                return replace(run, end=stop)
            rechecked = await self._gate.recheck(current)
            if isinstance(rechecked, RiskCode):
                return replace(run, end=TwapEnd.REFUSED, code=rechecked)
            if type(rechecked) is not ApprovedOrderIntent or (
                rechecked.intent_id,
                rechecked.book,
                rechecked.key,
                rechecked.side,
            ) != (approved.intent_id, approved.book, approved.key, approved.side):
                raise ToolError("E14_RECHECK_BINDING_REFUSED")
            current = rechecked
            quantity = slice_quantity(run, planned, rechecked.quantity)
            if quantity == 0:
                return replace(run, end=TwapEnd.COMPLETED)
            run = await self._one(run, current, planned.key, quantity, handoff_ns)
            if run.end is not None:
                return run
        return replace(run, end=TwapEnd.COMPLETED)

    async def _one(  # noqa: PLR0911 - each slice outcome ends or continues at its own step
        self,
        run: TwapRun,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        handoff_ns: int,
    ) -> TwapRun:
        report = await self._sender.dispatch_slice(
            approved, key, quantity, deadline_ns=self._now() + handoff_ns
        )
        if report.status is ExecStatus.NOT_SENT:
            # Provably unsent (a PRICE_BAND race included): the next slice reprices.
            return run
        if report.status is ExecStatus.REFUSED:
            return replace(run, end=TwapEnd.REFUSED, code=report.code)
        if report.status is ExecStatus.DUPLICATE:
            return replace(run, end=TwapEnd.UNRESOLVED, code=report.code)
        run = replace(run, sent=(*run.sent, (key, quantity)))
        if report.status is ExecStatus.RECORDED and report.order_state is OrderState.REJECTED:
            # A refused slice (a G12 PRICE_BAND race or a venue reject) filled nothing and is
            # never retried under its key; the next slice reprices from a fresh reference.
            return run
        record = self._journal.record(key)
        if type(record) is not DispatchRecord:
            return replace(run, end=TwapEnd.UNRESOLVED)
        filled = await self._fills.settled_fill(record, deadline_ns=self._now() + handoff_ns)
        if filled is None or filled < 0 or filled > quantity:
            return replace(run, end=TwapEnd.UNRESOLVED)
        run = replace(run, filled=run.filled + filled)
        if run.filled > 0 and not await self._protection.cover(approved, run.filled):
            return replace(run, end=TwapEnd.UNPROTECTED)
        return run


# --- the slice path over the E11 ports -----------------------------------------------------
class SliceAdmission(Protocol):
    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """Native TX1 of one slice row under its intent's reservation; None once committed."""
        ...


@dataclass(frozen=True, slots=True)
class _Slice:
    request: OrderRequest
    record: DispatchRecord


class EngineSlices:
    """The E11 path for one TWAP slice: fresh plan, slice, cap check, TX1, dispatch, OMS.

    The same steps and ports as ExecEngine.submit after its admission, with the slice's own key
    and quantity. Nothing is retried; a duplicate key never reaches the venue.
    """

    def __init__(  # noqa: PLR0913 - every production port is an explicit composition input
        self,
        *,
        clock: Clock,
        journal: ExecJournal,
        writes: VenueWrites,
        rows: tuple[WriteRow, ...],
        plans: PlanInputs,
        uncertainty: ClockUncertainty,
        orders: OrderRecords,
        oms: OrderAcknowledger,
        outcomes: OutcomePublisher,
        admission: SliceAdmission,
        timing: ExecTiming,
        boot_id: str,
    ) -> None:
        if (
            type(rows) is not tuple
            or any(type(row) is not WriteRow for row in rows)
            or type(timing) is not ExecTiming
            or type(boot_id) is not str
            or not boot_id
        ):
            raise ToolError("E14_COMPOSITION_REFUSED")
        self._clock = clock
        self._journal = journal
        self._writes = writes
        self._rows = rows
        self._plans = plans
        self._uncertainty = uncertainty
        self._orders = orders
        self._oms = oms
        self._outcomes = outcomes
        self._admission = admission
        self._timing = timing
        self._bounds: AcceptanceBounds = acceptance_bounds(timing)
        self._boot_id = boot_id
        self._locks: dict[InstrumentKey, asyncio.Lock] = {}

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ToolError("E14_CLOCK_REFUSED")
        return value

    def _row(self, segment: ContractVenue) -> WriteRow:
        rows = [
            row
            for row in self._rows
            if row.operation is WriteOperation.ORDER_NEW and row.segment is segment
        ]
        if len(rows) != 1:
            raise ToolError("E14_ROW_AMBIGUOUS_OR_MISSING")
        return rows[0]

    async def dispatch_slice(
        self,
        approved: ApprovedOrderIntent,
        key: DispatchKey,
        quantity: Decimal,
        *,
        deadline_ns: int,
    ) -> ExecutionReport:
        if (
            type(approved) is not ApprovedOrderIntent
            or type(key) is not DispatchKey
            or key.intent_id != approved.intent_id
            or key.purpose is not DispatchPurpose.PRIMARY
            or approved.book not in TWAP_BOOKS_ALLOWED
        ):
            raise ToolError("E14_SLICE_BINDING_REFUSED")
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise ToolError("E14_DEADLINE_REFUSED")
        lock = self._locks.setdefault(approved.key, asyncio.Lock())
        async with lock:
            if self._journal.dispatch_state(key) is not None:
                return ExecutionReport(
                    key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
                )
            stored = await self._stored(approved, key, quantity, deadline_ns)
            if isinstance(stored, RiskCode):
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=stored)
            code = self._admission.commit(stored.record)
            if code is not None:
                return ExecutionReport(key.intent_id, ExecStatus.REFUSED, code=code)
            return await self._handoff(stored)

    async def _stored(  # noqa: PLR0911 - each refusal ends the slice at its own step
        self, approved: ApprovedOrderIntent, key: DispatchKey, quantity: Decimal, deadline_ns: int
    ) -> _Slice | RiskCode:
        uncertainty = self._uncertainty.uncertainty_ns()
        if (
            type(uncertainty) is not int
            or uncertainty < 0
            or uncertainty > self._bounds.clock_uncertainty_ns
        ):
            return RiskCode.CLOCK_SKEW
        inputs = await self._plans.inputs(approved, key, deadline_ns=deadline_ns)
        if inputs is None:
            return RiskCode.STALE_MARKET_DATA
        spec, facts = inputs
        if type(facts) is not PlanFacts or facts.dispatch_key != key:
            raise ToolError("E14_PLAN_KEY_REFUSED")
        planned = plan_dispatch(approved, spec, facts)
        if isinstance(planned, Refusal):
            return planned.code
        request = slice_request(
            planned.request, quantity, spec, market=approved.order_kind is OrderKind.MARKET
        )
        if isinstance(request, Refusal):
            return request.code
        refusal = check_entry_cap(request, spec, facts)
        if refusal is not None:
            return refusal.code
        envelope = request.envelope
        if envelope is None:
            raise ToolError("E14_SLICE_ENVELOPE_REQUIRED")
        row = self._row(request.scope.segment)
        try:
            wire = build_write_request(
                WriteOperation.ORDER_NEW,
                request,
                endpoint_id=row.endpoint_id,
                request_id=request_id(key),
                client_id=request.client_id,
                envelope=request.envelope,
            )
        except WriteBuildError:
            return RiskCode.CALC_FAILURE
        digest = frame_sha256(wire)
        record = DispatchRecord(
            key=key,
            scope=request.scope,
            instrument=request.key,
            family=approved.family,
            kind=JournalOrderKind.ORDER,
            client_id=request.client_id,
            canonical_request=encode(wire),
            request_hash=digest,
            side=request.side,
            quantity=request.quantity,
            reduce_only=request.reduce_only,
            origin=envelope.origin,
            trade_id=None,
            safety_exit=False,
            journal_source="DB",
            recv_window_ms=self._timing.recv_window_write_ms,
            horizon_local_ns=stored_horizon_ns(deadline_ns, self._timing, self._bounds),
            gate_request_sha256=digest,
            tx2_boot_id=self._boot_id,
            sign_ts_ms=None,
        )
        return _Slice(request, record)

    async def _handoff(self, stored: _Slice) -> ExecutionReport:
        record = stored.record
        _, latest_sign = send_window(record, self._bounds)
        try:
            observation = await dispatch(
                self._journal,
                self._writes,
                WriteOperation.ORDER_NEW,
                self._row(record.scope.segment),
                stored.request,
                record,
                self._clock,
                boot_id=self._boot_id,
                deadline_ns=latest_sign,
                bounds=self._bounds,
            )
        except DispatchBindingError:
            if self._journal.dispatch_state(record.key) == "CREATED":
                return self._never_sent(record)
            return _unknown(record)
        if observation.stage is DispatchStage.NOT_SENT:
            return self._never_sent(record)
        if observation.stage is DispatchStage.ALREADY_HANDED:
            return ExecutionReport(
                record.key.intent_id, ExecStatus.DUPLICATE, code=RiskCode.DUPLICATE_INTENT
            )
        if observation.stage is DispatchStage.CLAIMED_NOT_SENT:
            return _unknown(record)
        return self._observed(record, observation)

    def _never_sent(self, record: DispatchRecord) -> ExecutionReport:
        order = self._orders.order(record.key)
        if type(order) is not OrderRecord or order.state is not OrderState.CREATED:
            raise ToolError("E14_CREATED_ORDER_REQUIRED")
        transition = self._outcomes.outcome(
            record.key, order, LocalEvidence(LocalAction.NOT_SENT, self._now())
        )
        return ExecutionReport(
            record.key.intent_id,
            ExecStatus.NOT_SENT,
            client_id=record.client_id,
            order_state=transition.order.state,
        )

    def _observed(
        self, record: DispatchRecord, observation: DispatchObservation
    ) -> ExecutionReport:
        result = observation.result
        order = self._orders.order(record.key)
        if result is None or type(order) is not OrderRecord or record.client_id is None:
            return _unknown(record)
        snapshot = result.snapshot
        if snapshot is not None and type(snapshot) is not VenueOrder:
            return _unknown(record)
        evidence = OrderEvidence(
            source=EvidenceSource.REST,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            observed_mono_ns=self._now(),
            result=VenueResult(result.outcome, snapshot),
        )
        try:
            updated, effects = apply_evidence(order, evidence)
        except ValueError:
            return _unknown(record)
        if updated.state is OrderState.ACKED and not effects:
            state = self._oms.acknowledge(record.key, order, evidence).order.state
        elif updated.state in _OUTCOME_STATES:
            state = self._outcomes.outcome(record.key, order, evidence).order.state
        else:
            return _unknown(record)
        if state is OrderState.UNKNOWN or state is None:
            return _unknown(record)
        return ExecutionReport(
            record.key.intent_id, ExecStatus.RECORDED, client_id=record.client_id, order_state=state
        )


def _unknown(record: DispatchRecord) -> ExecutionReport:
    return ExecutionReport(
        record.key.intent_id, ExecStatus.UNKNOWN_OUTCOME, client_id=record.client_id
    )


# --- query by client id: the fill of a slice and the failover resolution ------------------
async def query_order(
    reads: VenueReads, record: DispatchRecord, clock: Clock, *, deadline_ns: int
) -> OrderEvidence | None:
    """One READ of the order by its stored client id; None when the read gives no native facts.

    A not-found answer before the stored horizon is not ABSENT (P5 section 6): the caller keeps
    the row SENT for reconciliation.
    """
    if type(record) is not DispatchRecord or record.client_id is None:
        raise ToolError("E14_QUERY_RECORD_REFUSED")
    result = await reads.order_by_client_id(
        record.instrument, record.client_id, deadline_ns=deadline_ns
    )
    if (
        type(result) is not VenueResult
        or result.outcome.outcome_class is not OutcomeClass.ACCEPTED
        or type(result.snapshot) is not VenueOrder
        or result.snapshot.client_id != record.client_id
    ):
        return None
    observed = clock.monotonic_ns()
    if type(observed) is not int or observed < 0:
        raise ToolError("E14_CLOCK_REFUSED")
    return OrderEvidence(
        source=EvidenceSource.QUERY,
        scope=record.scope,
        key=record.instrument,
        family=record.family,
        client_id=record.client_id,
        observed_mono_ns=observed,
        result=VenueResult(result.outcome, result.snapshot),
    )


class QueryFills:
    """SliceFills by query: the executed quantity of a terminal slice order, else None."""

    def __init__(self, reads: VenueReads, clock: Clock) -> None:
        self._reads = reads
        self._clock = clock

    async def settled_fill(self, record: DispatchRecord, *, deadline_ns: int) -> Decimal | None:
        evidence = await query_order(self._reads, record, self._clock, deadline_ns=deadline_ns)
        if evidence is None or evidence.result is None:
            return None
        snapshot = evidence.result.snapshot
        if type(snapshot) is not VenueOrder or snapshot.status not in _TERMINAL_NATIVE:
            return None
        if record.quantity is None or snapshot.executed_quantity > record.quantity:
            return None
        return snapshot.executed_quantity


class FailoverAction(StrEnum):
    NEVER_SENT = "NEVER_SENT"
    QUERY = "QUERY"
    SETTLED = "SETTLED"


def failover_action(state: str | None) -> FailoverAction:
    """What a lost connection means for one dispatch row (P5 E14 connection failover).

    CREATED: TX2 never committed, so no byte left (the never-sent O2 applies). SENT: the write
    may be in flight, so it is INDETERMINATE and is resolved by a query of its client id, never
    by sending it again. Anything else is already settled.
    """
    if state == "CREATED":
        return FailoverAction.NEVER_SENT
    if state == "SENT":
        return FailoverAction.QUERY
    if state is None:
        raise ToolError("E14_FAILOVER_ROW_MISSING")
    return FailoverAction.SETTLED


class FailoverResolver:
    """After a connection loss: query, never re-send; a client id travels on one connection."""

    def __init__(self, *, journal: ExecJournal, reads: VenueReads, clock: Clock) -> None:
        self._journal = journal
        self._reads = reads
        self._clock = clock

    def may_carry(self, key: DispatchKey) -> bool:
        """A (spare) connection may carry only a dispatch key that has no row: a new client id."""
        if type(key) is not DispatchKey:
            raise ToolError("E14_FAILOVER_KEY_REFUSED")
        return self._journal.dispatch_state(key) is None

    async def resolve(self, key: DispatchKey, *, deadline_ns: int) -> OrderEvidence | None:
        """The QUERY evidence of a SENT row for the OMS, or None (the row stays SENT)."""
        if failover_action(self._journal.dispatch_state(key)) is not FailoverAction.QUERY:
            return None
        record = self._journal.record(key)
        if type(record) is not DispatchRecord:
            raise ToolError("E14_FAILOVER_ROW_MISSING")
        return await query_order(self._reads, record, self._clock, deadline_ns=deadline_ns)
