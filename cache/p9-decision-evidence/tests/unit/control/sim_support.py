"""SimExchange-backed ports of the 7.7 procedures for the E16 RC-FT and EX-T cases.

``SimVenue`` lists both order stores and the positions from a deterministic SimExchange (never
from core.db) and sends every procedure step as its exact venue_models request
(``emergency.step_intent``) through SimExchange's own write path with a DispatchToken of the
step's deterministic key. The virtual account is the SIMULATION book (SimExchange serves only
virtual books); the procedures run on that book with the same code as on LIVE. Nothing here
opens a socket, a database or a credential.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final, Literal

from tests.unit.sim import NOW, frame, order, profile
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.emergency import (
    AccountListing,
    ListedOrder,
    ListedPosition,
    ProcedureStep,
    StepOutcome,
    own_role,
    step_intent,
)
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind, PositionSide, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    RespType,
    StpMode,
    VenueAlgo,
    VenuePosition,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey

D = Decimal
DEADLINE: Final = 10**18
USD_M: Final = ContractVenue.USD_M
BTC: Final = InstrumentKey(USD_M, "BTCUSDT")
ETH: Final = InstrumentKey(USD_M, "ETHUSDT")
_GONE_CODES: Final = frozenset({-2011, -2013})


def _eth_profile(btc: VenueProfile) -> VenueProfile:
    table = synthetic_paper_table(ETH, btc.family)
    assert table is not None
    return VenueProfile.model_validate(
        btc.model_copy(update={"key": ETH, "profile_id": "E16-ETH-SYNTHETIC", "brackets": table}),
        strict=True,
    )


def two_symbol_sim(*, faults: tuple[Fault, ...] = ()) -> SimExchange:
    """A SIMULATION-book USD-M account listing BTCUSDT and ETHUSDT, both quoted 99/101."""
    btc = profile()
    eth = _eth_profile(btc)
    settings = SimSettings(
        scope=btc.capabilities.scope,
        profiles=(btc, eth),
        capital=tuple(
            SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10)
            for p in (btc, eth)
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        closed_client_id_reusable=False,
    )
    exchange = SimExchange(settings, ManualClock(NOW), FaultScript(faults))
    for key in (BTC, ETH):
        exchange.observe(key, frame())
    return exchange


def _profile_of(exchange: SimExchange, key: InstrumentKey) -> VenueProfile:
    return exchange.cores[key].profile


async def _place(exchange: SimExchange, request: OrderRequest | AlgoRequest) -> None:
    token = DispatchToken(request.dispatch_key)
    if type(request) is AlgoRequest:
        placed = (await exchange.submit_algo(token, request, deadline_ns=DEADLINE)).outcome
    else:
        assert type(request) is OrderRequest
        placed = (await exchange.submit_order(token, request, deadline_ns=DEADLINE)).outcome
    assert placed.outcome_class is OutcomeClass.ACCEPTED, placed


def entry(
    exchange: SimExchange,
    key: InstrumentKey,
    serial: int,
    quantity: str,
    *,
    price: str | None = None,
) -> OrderRequest:
    """Our own ENT order of the SIMULATION book (MARKET opens a position, LIMIT rests)."""
    return order(
        _profile_of(exchange, key),
        serial=serial,
        quantity=quantity,
        side=Side.BUY,
        price=price,
        tif=None if price is None else TimeInForce.GTC,
    )


def stop(exchange: SimExchange, key: InstrumentKey, serial: int, trigger: str) -> AlgoRequest:
    """Our own whole-position protective STOP_MARKET (role stp) of a long position."""
    p = _profile_of(exchange, key)
    dispatch = DispatchKey("ti_" + "1" * 25 + str(serial), DispatchPurpose.PROTECT_STOP, 0, 0)
    return AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.STP, BookLetter.SIMULATION, key.segment, 0),
        side=Side.SELL,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(trigger),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )


async def place(exchange: SimExchange, *requests: OrderRequest | AlgoRequest) -> None:
    for request in requests:
        await _place(exchange, request)


def _protects(algo: VenueAlgo, position: VenuePosition) -> bool:
    """Our own working stop on the closing side covering the whole position (verified)."""
    role = own_role(algo.client_id)
    closing = Side.SELL if position.signed_quantity > 0 else Side.BUY
    covered = algo.close_position is True or (
        algo.quantity is not None and algo.quantity >= abs(position.signed_quantity)
    )
    return (
        role is not None
        and role[0] is ClientIdRole.STP
        and algo.key == position.key
        and algo.side is closing
        and covered
    )


def _outcome(outcome: ClassifiedOutcome, *, cancel: bool) -> StepOutcome:
    if outcome.outcome_class is OutcomeClass.ACCEPTED:
        return StepOutcome.DONE
    if outcome.outcome_class is OutcomeClass.NOT_SENT:
        return StepOutcome.NOT_SENT
    if cancel and outcome.exchange_code in _GONE_CODES:
        return StepOutcome.GONE
    return StepOutcome.UNKNOWN  # indeterminate or unexplained: resolved by query, never resent


@dataclass
class SimVenue:
    """EmergencyReads and EmergencyActions over one SimExchange (the safety dispatch's shape)."""

    exchange: SimExchange
    trace: list[str] = field(default_factory=list)
    closes: list[tuple[str, Decimal, str]] = field(default_factory=list)
    listings: int = 0

    async def listing(self, *, deadline_ns: int) -> AccountListing:
        assert deadline_ns > 0
        self.listings += 1
        ex = self.exchange
        self.trace.append("read:openOrders")
        orders = await ex.working_orders(None, deadline_ns=DEADLINE)
        self.trace.append("read:openAlgoOrders")
        algos = await ex.working_algos(None, deadline_ns=DEADLINE)
        self.trace.append("read:positions")
        positions = await ex.positions(None, deadline_ns=DEADLINE)
        if orders.snapshot is None or algos.snapshot is None or positions.snapshot is None:
            raise RuntimeError("a listing read failed; the procedure never acts on a guess")
        listed: list[ListedOrder] = [
            ListedOrder(
                segment=row.key.segment,
                symbol=row.key.symbol,
                order_id=row.order_id,
                client_id=row.client_id,
                store=OrderKind.ORDER,
            )
            for row in orders.snapshot
        ]
        listed += [
            ListedOrder(
                segment=row.key.segment,
                symbol=row.key.symbol,
                order_id=row.algo_id,
                client_id=row.client_id,
                store=OrderKind.ALGO,
            )
            for row in algos.snapshot
        ]
        held: list[ListedPosition] = []
        for row in positions.snapshot:
            if row.signed_quantity == 0:
                continue
            long = row.signed_quantity > 0
            protected = any(_protects(algo, row) for algo in algos.snapshot)
            mark = row.mark_price if row.mark_price is not None else D(0)
            held.append(
                ListedPosition(
                    segment=row.key.segment,
                    symbol=row.key.symbol,
                    side=PositionSide.LONG if long else PositionSide.SHORT,
                    quantity=abs(row.signed_quantity),
                    notional_usd=abs(row.signed_quantity) * mark,
                    protection_verified=protected,
                )
            )
        return AccountListing(orders=tuple(listed), positions=tuple(held))

    async def cancel_by_id(self, step: ProcedureStep, *, deadline_ns: int) -> StepOutcome:
        assert deadline_ns > 0
        request = step_intent(step).request
        assert type(request) is CancelRequest
        token = DispatchToken(request.dispatch_key)
        self.trace.append(f"cancel:{request.store.value}:{request.client_id}")
        if request.store is OrderKind.ALGO:
            answer = (await self.exchange.cancel_algo(token, request, deadline_ns=DEADLINE)).outcome
        else:
            answer = (
                await self.exchange.cancel_order(token, request, deadline_ns=DEADLINE)
            ).outcome
        return _outcome(answer, cancel=True)

    async def reduce_close(
        self, step: ProcedureStep, *, side: PositionSide, role: ClientIdRole, deadline_ns: int
    ) -> StepOutcome:
        assert deadline_ns > 0
        request = step_intent(step, side=side, role=role).request
        assert type(request) is OrderRequest
        assert request.reduce_only is True
        self.trace.append(f"close:{role.value}:{request.key.symbol}")
        self.closes.append((request.key.symbol, request.quantity, request.client_id))
        result = await self.exchange.submit_order(
            DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
        )
        return _outcome(result.outcome, cancel=False)

    async def protect(
        self, step: ProcedureStep, *, side: PositionSide, stop_price: Decimal, deadline_ns: int
    ) -> StepOutcome:
        assert deadline_ns > 0
        request = step_intent(step, side=side, stop_price=stop_price).request
        assert type(request) is AlgoRequest
        self.trace.append(f"protect:{request.key.symbol}")
        result = await self.exchange.submit_algo(
            DispatchToken(request.dispatch_key), request, deadline_ns=DEADLINE
        )
        return _outcome(result.outcome, cancel=False)

    async def position(self, key: InstrumentKey) -> Decimal:
        result = await self.exchange.positions(key, deadline_ns=DEADLINE)
        assert result.snapshot is not None
        return result.snapshot[0].signed_quantity

    async def working(self) -> tuple[set[str], set[str]]:
        """The client ids still working in the order store and in the algo store."""
        orders = await self.exchange.working_orders(None, deadline_ns=DEADLINE)
        algos = await self.exchange.working_algos(None, deadline_ns=DEADLINE)
        assert orders.snapshot is not None
        assert algos.snapshot is not None
        return (
            {row.client_id for row in orders.snapshot if row.client_id is not None},
            {row.client_id for row in algos.snapshot if row.client_id is not None},
        )

    def writes(self) -> list[tuple[str, str | None, bool]]:
        """Every write that reached SimExchange: (operation, client id, executed)."""
        return [(call.operation, call.client_id, call.executed) for call in self.exchange.log]


class CrashError(BaseException):
    """A process death injected by a test journal (not an Exception: nothing catches it)."""


@dataclass
class CrashingJournal:
    """The FakeStepJournal semantics plus one injected crash: ``crash_at`` is
    ("after_send", kind) to die right after the send of the first step of that kind (left BEGUN),
    or ("before_send", kind) to die after ``begin`` and before the send."""

    states: dict[str, StepOutcome | Literal["BEGUN"]] = field(default_factory=dict)
    crash_at: tuple[str, str] | None = None
    crashed: bool = False

    def begin(self, step: ProcedureStep) -> None:
        self.states[step.step_id] = "BEGUN"
        if self._due("before_send", step):
            raise CrashError("killed before the send")

    def finish(self, step: ProcedureStep, outcome: StepOutcome) -> None:
        if self._due("after_send", step):
            raise CrashError("killed after the send, before the result was journaled")
        self.states[step.step_id] = outcome

    def state(self, step_id: str) -> StepOutcome | Literal["BEGUN"] | None:
        return self.states.get(step_id)

    def _due(self, moment: str, step: ProcedureStep) -> bool:
        if self.crashed or self.crash_at != (moment, step.kind.value):
            return False
        self.crashed = True
        return True
