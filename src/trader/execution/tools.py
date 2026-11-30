"""P5 E14 execution tools: post-only GTX with its TTL, IOC/FOK, the capped IOC, TWAP and failover.

The tools order and check; they add no authority. Prices, time-in-force and the TWAP schedule
come from trader_domain.exec_plan (plan_dispatch, cap_price, twap_schedule, slice_request), every
write goes through the ExecEngine (its one stored-request helper, TX1, the E11 dispatcher's
exclusive TX2 CAS, then one token-first write), and every answer is settled by the E2 machine
and the OMS ports.
Nothing here signs, opens a connection or retries a write.

- GTX: exec_plan keeps a GTX a GTX (never coerced to a taker TIF) and sets its TTL cancel time.
  A would-take reject (-5022) is a terminal no-fill: ``entry_result`` is NO_FILL and releases
  the whole quantity; no tool re-sends it, as a taker or otherwise.
- IOC: the remainder is EXPIRED and the partial fill is kept (PARTIAL_KEPT). FOK: a no-fill
  (-5021) is terminal (NO_FILL).
- Maximum slippage: a risk-increasing entry or ADD is a marketable LIMIT IOC (MARKET is always a
  capped IOC on LIVE and PAPER, so paper measures what live does; there is no switch). The cap is
  exec_plan's reference x (1 +/- bps / 10^4), clipped inside PERCENT_PRICE and marketTakeBound.
  ``check_entry_cap`` re-checks every TWAP slice request before it is stored and refuses
  NTC.EXCESSIVE_SLIPPAGE when its limit price is beyond the cap or venue price band. A later
  quote beyond the limit can leave it unfilled; the limit still bounds every fill. The cap never
  applies to reduce-only, protective or emergency closes (``cap_applies``).
- TWAP (books in exec.twap.books only; LIVE is refused by construction): ``TwapRunner`` is the
  ExecEngine's TwapPort. Inside the engine's admission ``plan_twap`` slices a capped IOC entry
  whose quantity exceeds exec.twap.depth_fraction_trigger of the visible depth inside the cap;
  the engine stores slice 0 under the admission (which reserves the whole approval) and sends
  every later slice through its own ``dispatch_slice`` under its own dispatch key (the slice
  index is in the cid hash). ``SliceReservation`` is the schedule's hold on the native risk
  ledger (``SliceLedger``, trader.risk.slices.LedgerSlices): it opens the schedule under the
  admission's reservation before slice 0 leaves, binds every later slice's client id and share
  under that SAME reservation (never above the approval), releases the share of a NOT_SENT or
  REJECTED slice (and the unfilled part of a settled one), and its END releases the unsent
  remainder when the run ends (completed, max_slices, a stop, a refusal).
  The runner rechecks the RiskGate before each slice, sends min(planned, recheck-approved
  remainder, unsent approved remainder), waits for protection to cover the filled quantity
  before the next slice, and ends the schedule on a gate close, STOP LIVE, a kill trip (checked
  after the interval wait and again right before each send), an unresolved slice or a restart.
  A restart never re-slices: the stored slice-0 row makes the intent a DUPLICATE in the engine,
  and a later stored row ends the run (``restore_twap``); the restart scan releases the shares
  of the slice rows it settled NOT_SENT and ENDs every schedule no run holds
  (``TwapRunner.restart``).
- Connection failover (REST only; the spare connection is the safe box's): a write in flight on
  a failed connection is INDETERMINATE and is resolved by a query of its client id
  (``FailoverResolver``); a new connection never carries the same client id again. There is no
  alternative host and no WebSocket API order entry (BX-ENV-06).
"""

from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol, runtime_checkable

from trader.execution.engine import (
    AsyncSliceAdmission,
    ExecJournal,
    ExecStatus,
    ExecutionReport,
    SliceAdmission,
    SliceSender,
)
from trader_domain.clock import Clock
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    EvidenceSource,
    OrderEvidence,
    OrderRecord,
    OrderState,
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
from trader_domain.guard_wire import GateEffect
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import DepthLevel, InstrumentRiskSpec
from trader_domain.risk_intent import OrderKind, RiskBook, TimeInForce
from trader_domain.risk_reservations import ScheduleView
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    Tif,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_ports import VenueReads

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
    """Refuse an entry IOC/FOK limit priced beyond its cap or venue price band.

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
    price = request.price
    if request.side is Side.BUY:
        beyond = price > cap or price > upper
    else:
        beyond = price < cap or price < lower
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

    None: the book is not in exec.twap.books, the entry is not a capped IOC or GTX (a FOK is
    all or nothing), or the approved quantity is at most
    exec.twap.depth_fraction_trigger of the visible depth. Quantities use the instrument's
    native unit. IOC depth is inside the planned slice-0 price; GTX uses the opposite touch
    for sizing while preserving its separate post-only limit.
    """
    if type(config) is not ToolConfig:
        raise ToolError("E14_TOOL_CONFIG_REFUSED")
    if approved.book not in config.twap_books or not (
        approved.order_kind is OrderKind.MARKET
        or approved.time_in_force in {TimeInForce.IOC, TimeInForce.GTX}
    ):
        return None
    planned = plan_dispatch(approved, spec, facts)
    if isinstance(planned, Refusal):
        return planned
    # A post-only limit cannot cross the opposite touch. Its sizing depth is the
    # opposite touch, while its actual limit remains the explicitly approved price.
    maker = planned.request.tif is Tif.GTX
    price = facts.best_opposite if maker else planned.request.price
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
        depth_price_limit=price if maker else None,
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


_UNSETTLED_ENDS: Final = frozenset({TwapEnd.UNRESOLVED, TwapEnd.UNPROTECTED, TwapEnd.RESTART})
_STOP_CODES: Final = MappingProxyType(
    {
        TwapEnd.KILL_TRIP: RiskCode.KILL_SWITCH_ACTIVE,
        TwapEnd.STOP_LIVE: RiskCode.LIVE_NOT_AUTHORIZED,
        TwapEnd.GATE_CLOSED: RiskCode.BOOK_DISABLED,
    }
)
"""The refusal of an entry whose schedule would start while a stop is in force."""


@dataclass(frozen=True, slots=True)
class TwapRun:
    """One schedule's progress. ``sent`` lists every slice whose bytes may have left (a stored
    row that left CREATED); its sum never exceeds ``approved_quantity``. ``reports`` are the
    engine's report of each dispatched slice, in order."""

    intent_id: str
    approved_quantity: Decimal
    slices: tuple[TwapSlice, ...]
    sent: tuple[tuple[DispatchKey, Decimal], ...] = ()
    filled: Decimal = Decimal(0)
    end: TwapEnd | None = None
    code: RiskCode | None = None
    reports: tuple[ExecutionReport, ...] = ()

    def __post_init__(self) -> None:
        if self.sent_quantity > self.approved_quantity:
            raise ToolError("E14_TWAP_ABOVE_APPROVAL")

    @property
    def sent_quantity(self) -> Decimal:
        return sum((quantity for _, quantity in self.sent), Decimal(0))

    @property
    def report(self) -> ExecutionReport:
        """The intent's answer: UNKNOWN_OUTCOME (the last slice's cid) while a slice is
        unresolved, unprotected or restarted; REFUSED or NOT_SENT when no slice left; else
        RECORDED. ``order_state`` is None: no single order is the schedule's state."""
        last = self.reports[-1].client_id if self.reports else None
        if self.end is None or self.end in _UNSETTLED_ENDS:
            return ExecutionReport(
                self.intent_id, ExecStatus.UNKNOWN_OUTCOME, client_id=last, code=self.code
            )
        if not self.sent:
            status = ExecStatus.REFUSED if self.code is not None else ExecStatus.NOT_SENT
            return ExecutionReport(self.intent_id, status, client_id=last, code=self.code)
        return ExecutionReport(self.intent_id, ExecStatus.RECORDED, client_id=last, code=self.code)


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
    """The stored PRIMARY rows of this intent as an ended (RESTART) run, None when it has none.

    TwapRunner.run starts only when slice 0's row is the intent's only row; any later row means
    a run began before, and the rest is never re-sliced from the original quantity (the stored
    rows are the engine's restart scan's: O2 or reconciliation).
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
        """RiskGate before each slice: the current approval, or the refusal.

        Legacy IOC rechecks size the whole target. A native maker continuation
        approval sizes the unsent remainder of its immutable original parent.
        """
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


class MakerSliceSettlement(Protocol):
    async def settled_maker_fill(
        self, record: DispatchRecord, *, handoff_ns: int,
    ) -> Decimal | None:
        """Protect partial fills, cancel at the original GTX TTL, then return a final fill.

        The producer reads the child's committed plan origin for its immutable
        original cancel time and uses original_due + handoff_ns as its terminal
        deadline. It uses its existing financial owner and durable cancel path and
        returns None if terminal state or protection cannot be established. A new
        child cannot start while this child works. There is no retry as a taker.
        """
        ...


class SliceProtection(Protocol):
    async def cover(self, approved: ApprovedOrderIntent, filled: Decimal) -> bool:
        """True once protection covers ``filled`` (E12); False ends the schedule."""
        ...


class DepthReading(Protocol):
    async def depth(
        self, approved: ApprovedOrderIntent, spec: InstrumentRiskSpec, *, deadline_ns: int
    ) -> tuple[DepthLevel, ...] | None:
        """Fresh opposite-side depth in spec.quantity_unit (OKX: contracts), else None."""
        ...


class SliceLedger(Protocol):
    """The native SliceAdmission of the risk ledger (trader.risk.slices.LedgerSlices)."""

    def schedule(self, book: RiskBook, intent_id: str) -> ScheduleView | None:
        """The intent's opened schedule (its shares and what they hold), else None."""
        ...

    def open(self, first: DispatchRecord) -> RiskCode | None:
        """Slice 0's share under the reservation its admission dispatched; None once open."""
        ...

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        """TX1 of one later slice row under the SAME reservation; None once committed."""
        ...

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        """The TERMINAL of one settled slice order (0 frees a NOT_SENT or REJECTED share)."""
        ...

    def end(self, book: RiskBook, intent_id: str) -> RiskCode | None:
        """The schedule's END: the unsent remainder is released; None once ended."""
        ...

    def end_open(self, book: RiskBook) -> tuple[str, ...]:
        """At a restart: END every opened schedule of ``book``; the intent ids ended."""
        ...


@runtime_checkable
class AsyncSliceLedger(SliceLedger, Protocol):
    """Optional physical native operations on the SAME original schedule owner.

    A successful None follows the actual FULL receipt. The owner retains work and
    uncertainty across cancellation; release/END use its once-captured registered
    cleanup observation budget, without renewing any send horizon.
    """

    async def open_async(self, first: DispatchRecord, *, deadline_ns: int) -> RiskCode | None: ...

    async def commit_async(
        self, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None: ...

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None: ...

    async def end_async(self, book: RiskBook, intent_id: str) -> RiskCode | None: ...


class SliceReservation:
    """The SliceAdmission of one admitted schedule: every slice under ONE reservation.

    The engine's admission reserved the whole approval and committed slice 0's row under it
    (``first``). ``open`` declares slice 0's share on the native ledger (``port``) before slice
    0 can leave. Every later slice row is committed through ``port`` (the native TX1 of a slice
    row: its client id and share bound under the same reservation, then its row) only while the
    shares the ledger holds plus the new one stay at most the approved quantity; a share the
    ledger released (a NOT_SENT or REJECTED slice) holds nothing. A row of another intent, side,
    instrument or scope, a reduce-only row, a slice index that does not follow the last, or a
    quantity beyond the approval never reaches the port (RISK.CALC_FAILURE). ``release`` settles
    a share of this schedule only, and ``end`` releases the unsent remainder.
    """

    def __init__(
        self,
        *,
        approved: ApprovedOrderIntent,
        first: DispatchRecord,
        port: SliceLedger,
    ) -> None:
        if (
            type(approved) is not ApprovedOrderIntent
            or type(first) is not DispatchRecord
            or first.key != DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            or first.quantity is None
            or first.quantity > approved.quantity
            or first.reduce_only
            or first.side is not approved.side
            or first.instrument != approved.key
        ):
            raise ToolError("E14_SLICE_RESERVATION_REFUSED")
        if any(
            getattr(port, name, None) is not None
            for name in ("open_async", "commit_async", "release_async", "end_async")
        ) and not isinstance(port, AsyncSliceLedger):
            raise ToolError("E14_COMPLETE_ASYNC_SLICE_LEDGER_REQUIRED")
        self._approved = approved
        self._first = first
        self._port = port
        self._rows: list[DispatchRecord] = [first]

    def open(self) -> RiskCode | None:
        """Open the schedule on the ledger before slice 0 leaves; a refusal means slice 0 is
        never sent."""
        return self._port.open(self._first)

    async def open_async(self, *, deadline_ns: int) -> RiskCode | None:
        port = self._port
        if not isinstance(port, AsyncSliceLedger):
            return self.open()
        if type(deadline_ns) is not int or deadline_ns < 0:
            return RiskCode.CALC_FAILURE
        return await port.open_async(self._first, deadline_ns=deadline_ns)

    def outstanding(self) -> Decimal:
        """What the schedule's shares hold on the ledger; the whole approval while the schedule
        is not open or cannot be read (nothing more can then be bound)."""
        view = self._port.schedule(self._approved.book, self._approved.intent_id)
        if type(view) is not ScheduleView or view.ended:
            return self._approved.quantity
        return view.held

    def _commit_refusal(self, record: DispatchRecord) -> RiskCode | None:
        first, last = self._first, self._rows[-1]
        if (
            type(record) is not DispatchRecord
            or record.key.intent_id != first.key.intent_id
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.key.attempt != 0
            or record.key.slice <= last.key.slice
            or (record.scope, record.instrument, record.side, record.kind)
            != (first.scope, first.instrument, first.side, first.kind)
            or record.reduce_only
            or record.quantity is None
            or record.quantity <= 0
            or self.outstanding() + record.quantity > self._approved.quantity
        ):
            # Never a slice row above the reserved approval or outside its intent.
            return RiskCode.CALC_FAILURE
        return None

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        refusal = self._commit_refusal(record)
        if refusal is not None:
            return refusal
        code = self._port.commit(record)
        if code is None:
            self._rows.append(record)
        return code

    async def commit_async(self, record: DispatchRecord, *, deadline_ns: int) -> RiskCode | None:
        port = self._port
        if not isinstance(port, AsyncSliceLedger):
            return self.commit(record)
        refusal = self._commit_refusal(record)
        if refusal is not None:
            return refusal
        if type(deadline_ns) is not int or deadline_ns < 0:
            return RiskCode.CALC_FAILURE
        code = await port.commit_async(record, deadline_ns=deadline_ns)
        if code is None:
            self._rows.append(record)
        return code

    def _release_refusal(self, record: DispatchRecord) -> RiskCode | None:
        if type(record) is not DispatchRecord or record not in self._rows:
            return RiskCode.CALC_FAILURE
        return None

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        """The TERMINAL of one of THIS schedule's slice orders (``filled`` executed)."""
        refusal = self._release_refusal(record)
        if refusal is not None:
            return refusal
        return self._port.release(record, filled)

    async def release_async(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        port = self._port
        if not isinstance(port, AsyncSliceLedger):
            return self.release(record, filled)
        refusal = self._release_refusal(record)
        if refusal is not None:
            return refusal
        return await port.release_async(record, filled)

    def end(self) -> RiskCode | None:
        """The schedule's END: its unsent remainder is released."""
        return self._port.end(self._approved.book, self._approved.intent_id)

    async def end_async(self) -> RiskCode | None:
        port = self._port
        if not isinstance(port, AsyncSliceLedger):
            return self.end()
        return await port.end_async(self._approved.book, self._approved.intent_id)


class TwapRunner:
    """The ExecEngine's TwapPort: one schedule, never a slice twice, never above the approval.

    The engine stores and sends slice 0 inside its admission and every later slice through its
    own ``dispatch_slice`` (the SliceSender); the runner only orders the schedule: the interval
    wait, a stop check after it, the RiskGate recheck, a stop check right before each send, the
    slice quantity, the settled fill and the protection cover before the next slice.
    """

    def __init__(  # noqa: PLR0913 - every port is an explicit composition input
        self,
        *,
        clock: Clock,
        journal: ExecJournal,
        gate: SliceGate,
        control: TwapControl,
        waiter: Waiter,
        fills: SliceFills,
        protection: SliceProtection,
        depth: DepthReading,
        admission: SliceLedger,
        config: ToolConfig,
        maker: MakerSliceSettlement | None = None,
    ) -> None:
        if type(config) is not ToolConfig:
            raise ToolError("E14_TOOL_CONFIG_REFUSED")
        self._clock = clock
        self._journal = journal
        self._gate = gate
        self._control = control
        self._waiter = waiter
        self._fills = fills
        self._protection = protection
        self._depth = depth
        self._admission = admission
        self._config = config
        self._maker = maker

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ToolError("E14_CLOCK_REFUSED")
        return value

    def applies(self, approved: ApprovedOrderIntent) -> bool:
        return type(approved) is ApprovedOrderIntent and approved.book in self._config.twap_books

    async def schedule(
        self,
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        *,
        deadline_ns: int,
    ) -> tuple[TwapSlice, ...] | Refusal | None:
        """``plan_twap`` over the current visible depth; no fresh depth is a refusal (an entry
        that might need slicing is never sent whole on a guess), and so is a stop in force: no
        schedule starts while a gate close, STOP LIVE or a kill trip holds."""
        if not self.applies(approved):
            return None
        if approved.time_in_force is TimeInForce.GTX and self._maker is None:
            # Whole GTX behavior stays available when no durable maker lifecycle
            # is composed. A terminal-only IOC query cannot manage a resting child.
            return None
        stop = self._control.stop_reason()
        if stop is not None:
            return Refusal(_STOP_CODES.get(stop, RiskCode.CALC_FAILURE))
        depth = await self._depth.depth(approved, spec, deadline_ns=deadline_ns)
        if depth is None:
            return Refusal(RiskCode.MISSING_ORDER_BOOK)
        return plan_twap(approved, spec, facts, depth, self._config)

    def shape(
        self,
        approved: ApprovedOrderIntent,
        planned: OrderRequest,
        quantity: Decimal,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
    ) -> OrderRequest | Refusal:
        """The slice of a fresh plan (slice_request, never above the planned quantity), then
        ``check_entry_cap``."""
        request = slice_request(
            planned, quantity, spec, market=approved.order_kind is OrderKind.MARKET
        )
        if isinstance(request, Refusal):
            return request
        refusal = check_entry_cap(request, spec, facts)
        if refusal is not None:
            return refusal
        return request

    def reservation(self, approved: ApprovedOrderIntent, first: DispatchRecord) -> SliceReservation:
        return SliceReservation(approved=approved, first=first, port=self._admission)

    def restart(self) -> tuple[str, ...]:
        """The restart scan's TWAP step, after the engine settled every CREATED row NOT_SENT:
        release the share of each slice row settled NOT_SENT, then END every opened schedule
        of the TWAP books (no run of this process holds one; a schedule is never re-sliced).
        A SENT slice keeps its share for reconciliation. The intent ids ended."""
        for key in self._journal.load_keys():
            if key.purpose is not DispatchPurpose.PRIMARY:
                continue
            record = self._journal.record(key)
            if (
                type(record) is not DispatchRecord
                or record.scope.book not in self._config.twap_books
                or self._journal.dispatch_state(key) != "NOT_SENT"
            ):
                continue
            view = self._admission.schedule(record.scope.book, key.intent_id)
            if type(view) is ScheduleView and record.client_id in dict(view.shares):
                self._admission.release(record, Decimal(0))
        return tuple(
            intent_id
            for book in sorted(self._config.twap_books)
            for intent_id in self._admission.end_open(book)
        )

    async def run(
        self,
        sender: SliceSender,
        approved: ApprovedOrderIntent,
        slices: tuple[TwapSlice, ...],
        *,
        first: ExecutionReport,
        handoff_ns: int,
        reservation: SliceAdmission,
    ) -> TwapRun:
        """Settle slice 0 (``first``, sent by the engine) and send the rest through ``sender``;
        ``handoff_ns`` is each later slice's handoff budget and ``reservation`` the schedule's
        hold on the ledger (each settled share is released through it)."""
        if not self.applies(approved):
            raise ToolError("E14_TWAP_BOOK_REFUSED")
        if (
            type(handoff_ns) is not int
            or handoff_ns <= 0
            or type(slices) is not tuple
            or not slices
            or type(first) is not ExecutionReport
            or first.intent_id != approved.intent_id
        ):
            raise ToolError("E14_TWAP_INPUT_REFUSED")
        if any(
            type(item) is not TwapSlice
            or item.key != DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, index)
            for index, item in enumerate(slices)
        ):
            raise ToolError("E14_TWAP_SLICE_KEYS_REFUSED")
        restored = restore_twap(self._journal, approved)
        if restored is None:
            raise ToolError("E14_TWAP_FIRST_ROW_MISSING")
        if [key for key, _ in restored.sent] != [slices[0].key]:
            # A later slice row means a run began before: never re-slice (CP-T, M5-92).
            return restored
        run = TwapRun(approved.intent_id, approved.quantity, slices)
        run = await self._settle(run, approved, slices[0], first, handoff_ns, reservation)
        current = approved
        for planned in slices[1:]:
            if run.end is not None:
                return run
            step = await self._next(run, current, planned)
            if isinstance(step, TwapRun):
                return step
            current, quantity = step
            report = await sender.dispatch_slice(
                current, planned.key, quantity, deadline_ns=self._now() + handoff_ns
            )
            run = await self._settle(
                run, current, replace(planned, quantity=quantity), report, handoff_ns, reservation
            )
        return run if run.end is not None else replace(run, end=TwapEnd.COMPLETED)

    async def _next(
        self, run: TwapRun, current: ApprovedOrderIntent, planned: TwapSlice
    ) -> tuple[ApprovedOrderIntent, Decimal] | TwapRun:
        """The rechecked approval and quantity of the next slice, or the run's end."""
        stop = self._control.stop_reason()
        if stop is None:
            await self._waiter.until(planned.due_mono_ns)
            # A stop that arrived during the interval wait ends the schedule here.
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
            rechecked.order_kind,
            rechecked.time_in_force,
        ) != (
            current.intent_id, current.book, current.key, current.side,
            current.order_kind, current.time_in_force,
        ):
            raise ToolError("E14_RECHECK_BINDING_REFUSED")
        if current.time_in_force is TimeInForce.GTX:
            # A genuine fresh maker candidate already sizes the unsent remainder;
            # subtracting prior wire shares again would halve the budget twice.
            quantity = max(Decimal(0), min(
                planned.quantity, rechecked.quantity, run.approved_quantity - run.sent_quantity,
            ))
        else:
            quantity = slice_quantity(run, planned, rechecked.quantity)
        if quantity == 0:
            return replace(run, end=TwapEnd.COMPLETED)
        # A stop that arrived during the recheck still ends the schedule before any send.
        stop = self._control.stop_reason()
        if stop is not None:
            return replace(run, end=stop)
        return rechecked, quantity

    async def _released(
        self, run: TwapRun, reservation: SliceAdmission, key: DispatchKey, filled: Decimal
    ) -> TwapRun:
        """The settled share on the ledger; a release the ledger refuses ends the schedule."""
        record = self._journal.record(key)
        code: RiskCode | None
        if type(record) is not DispatchRecord:
            code = RiskCode.CALC_FAILURE
        elif isinstance(reservation, AsyncSliceAdmission):
            code = await reservation.release_async(record, filled)
        else:
            code = reservation.release(record, filled)
        return run if code is None else replace(run, end=TwapEnd.UNRESOLVED, code=code)

    async def _settle(  # noqa: PLR0911 - each slice outcome ends or continues at its own step
        self,
        run: TwapRun,
        approved: ApprovedOrderIntent,
        planned: TwapSlice,
        report: ExecutionReport,
        handoff_ns: int,
        reservation: SliceAdmission,
    ) -> TwapRun:
        key, quantity = planned.key, planned.quantity
        run = replace(run, reports=(*run.reports, report))
        if report.status is ExecStatus.NOT_SENT:
            # Provably unsent (a PRICE_BAND race included): its share is released and the
            # next slice reprices.
            return await self._released(run, reservation, key, Decimal(0))
        if report.status is ExecStatus.REFUSED:
            return replace(run, end=TwapEnd.REFUSED, code=report.code)
        if report.status is ExecStatus.DUPLICATE:
            return replace(run, end=TwapEnd.UNRESOLVED, code=report.code)
        run = replace(run, sent=(*run.sent, (key, quantity)))
        if report.status is ExecStatus.RECORDED and report.order_state is OrderState.REJECTED:
            # A refused slice (a G12 PRICE_BAND race or a venue reject) filled nothing and is
            # never retried under its key; its share is released and the next slice reprices
            # from a fresh reference.
            return await self._released(run, reservation, key, Decimal(0))
        record = self._journal.record(key)
        if type(record) is not DispatchRecord or record.quantity != quantity:
            return replace(run, end=TwapEnd.UNRESOLVED)
        if approved.time_in_force is TimeInForce.GTX:
            maker = self._maker
            if maker is None:
                return replace(run, end=TwapEnd.UNRESOLVED)
            filled = await maker.settled_maker_fill(record, handoff_ns=handoff_ns)
        else:
            filled = await self._fills.settled_fill(record, deadline_ns=self._now() + handoff_ns)
        if filled is None or filled < 0 or filled > quantity:
            # Not terminal yet, or a reading no slice order can give: never the next slice.
            return replace(run, end=TwapEnd.UNRESOLVED)
        run = await self._released(
            replace(run, filled=run.filled + filled), reservation, key, filled
        )
        if run.end is not None:
            return run
        if run.filled > 0 and not await self._protection.cover(approved, run.filled):
            return replace(run, end=TwapEnd.UNPROTECTED)
        return run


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
