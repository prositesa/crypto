"""Recorded zero-fault Model-R/T2 Lab/PAPER wrapper composition, SOURCE scope only.

One synthetic recorded USD-M/USDT day feeds the original public read adapter,
ReferenceFinance, SimExchange and PaperVenue. BACKTEST/SIM use genuine P4
Risk/DispatchPlan with their native envelopes and separate virtual books.
PAPER uses its original public synthetic request API and FULL repository,
reopening an exposed funded position. It refuses a genuine risk envelope
without the original economic Source; no approved envelope is stripped.
SIM is driven and inspected through its public wrapper ports at the recorded
exchange/availability instants. Comparison covers money/fills/funding and native
millisecond timestamps; it claims no cross-book hash or SIM persistence parity.
This is neither native transport/latency measurement, calibrated eligibility,
live protection, closed-trade R nor phase acceptance.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import Faults, Inputs, Intents, Rig, Waiter
from tests.unit.risk.engine_support import EngineCase, entry_case, on_book
from tests.unit.sim import profile as neutral_profile
from trader.adapters.base.transport.model import Deadlines, HttpMethod, HttpRequest, HttpResponse
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.client import ReadClient
from trader.adapters.binance.endpoints import HostKind
from trader.adapters.binance.market_client import BinanceMarketClient, exchange_now_from_owned
from trader.adapters.binance.settings import BinanceReadSettings
from trader.adapters.paper.market import PaperMarket
from trader.adapters.paper.settings import PaperCapital, PaperSettings
from trader.adapters.paper.venue import PaperVenue
from trader.adapters.paper.wire import PaperWire
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.store.migrate import paper_database_settings
from trader.store.repos.paper import PaperRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ClockOffsetEstimator, ManualClock, OffsetSample
from trader_domain.exchange_models import AlgoStatus, Side, TimeInForce
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    client_id,
)
from trader_domain.exec_plan import DispatchPlan, PlanFacts, RemainderPolicy, plan_dispatch
from trader_domain.guard_wire import GlobalSteps, VenueSteps
from trader_domain.latency_model import Profile
from trader_domain.market_quality import RestRttWindow
from trader_domain.paper_ports import PaperContractPrint, PaperEngineRecord, encode_transition
from trader_domain.paper_queue import QueuePolicy
from trader_domain.replay_events import (
    AggTradePrint,
    FundingSettled,
    ReplayEvent,
    event_order_key,
    parse_event,
)
from trader_domain.risk_ceilings import PaperSteps
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import OrderKind, RiskBook, TradeIntent, WorkingType
from trader_domain.risk_money import FundingModel, LiquidationStatus
from trader_domain.risk_state import RiskObservation, RiskPolicy
from trader_domain.venue_core import CoreSnapshot, CoreTrade, LiquidityLevel, MarketFrame
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    OrderRequest,
    RespType,
    StpMode,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualAccountConfig, VirtualSeedOrigin
from trader_lab.finance import ReferenceBook, ReferenceFinance, ReferenceFinanceInput

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader_domain.contract_family import ContractFamily
    from trader_domain.paper_queue import QueueProfile
    from trader_domain.venues import InstrumentKey


D = Decimal
ORIGIN = "https://recorded-parity.invalid"


@dataclass(frozen=True)
class OrderTerms:
    """Original synthetic recording DATA, never risk or financial publication authority."""

    quantity: Decimal
    entry_price: Decimal
    stop_price: Decimal
    gtd_s: int


@dataclass(frozen=True)
class Tape:
    """The content hash associates actual manifest DATA; it authenticates no producer."""

    source_sha256: str
    events: tuple[ReplayEvent, ...]
    depth_bodies: tuple[bytes, ...]
    marks: tuple[Decimal, ...]
    order: OrderTerms


def recorded_tape(path: Path, now: int, key: InstrumentKey, family: ContractFamily) -> Tape:
    events: tuple[ReplayEvent, ...] = (
        AggTradePrint(
            exchange_ns=now,
            available_ns=now,
            key=key,
            family=family,
            epoch_id="parity-recording",
            source_ref="recorded:trade:1",
            seq=1,
            trade_id="recorded:aggregate:1",
            price=D("82784.40"),
            quantity=D(1),
            buyer_maker=False,
        ),
        AggTradePrint(
            exchange_ns=now + NS_PER_MS,
            available_ns=now + NS_PER_MS,
            key=key,
            family=family,
            epoch_id="parity-recording",
            source_ref="recorded:trade:2",
            seq=2,
            trade_id="recorded:aggregate:2",
            price=D("82759.90"),
            quantity=D("0.001"),
            buyer_maker=True,
        ),
        FundingSettled(
            exchange_ns=now + 2 * NS_PER_MS,
            available_ns=now + 2 * NS_PER_MS,
            key=key,
            family=family,
            epoch_id="parity-recording",
            source_ref="recorded:funding:1",
            seq=1,
            rate=D("0.0001"),
            interval_ns=28_800_000_000_000,
            funding_model=FundingModel.DISCRETE,
        ),
        AggTradePrint(
            exchange_ns=now + 3 * NS_PER_MS,
            available_ns=now + 3 * NS_PER_MS,
            key=key,
            family=family,
            epoch_id="parity-recording",
            source_ref="recorded:trade:3",
            seq=3,
            trade_id="recorded:aggregate:3",
            price=D("81500.00"),
            quantity=D(1),
            buyer_maker=False,
        ),
    )
    sides = (
        ("82784.30", "82784.40"),
        ("82784.30", "82784.40"),
        ("82759.90", "82760.00"),
        ("81499.90", "81500.00"),
    )
    body = canonical_bytes(
        {
            "scope": "SYNTHETIC_RECORDED_BINANCE_USDM_USDT_SINGLE_DAY_MODEL_R",
            "order": {
                "quantity": "0.001",
                "entry_price": "82760.00",
                "stop_price": "81518.60",
                "gtd_s": 601,
            },
            "events": [json.loads(row.model_dump_json()) for row in events],
            "depth": [
                {
                    "lastUpdateId": 500 + index,
                    "E": row.exchange_ns // NS_PER_MS,
                    "T": row.exchange_ns // NS_PER_MS,
                    "bids": [[bid, "1"]],
                    "asks": [[ask, "1"]],
                }
                for index, (row, (bid, ask)) in enumerate(zip(events, sides, strict=True))
            ],
            "marks": ["82784.40", "82784.40", "82760.00", "81500.00"],
        }
    )
    path.write_bytes(body)
    original = path.read_bytes()
    decoded = json.loads(original)
    return Tape(
        sha256(original).hexdigest(),
        tuple(parse_event(canonical_bytes(row)) for row in decoded["events"]),
        tuple(canonical_bytes(row) for row in decoded["depth"]),
        tuple(D(value) for value in decoded["marks"]),
        OrderTerms(
            D(decoded["order"]["quantity"]),
            D(decoded["order"]["entry_price"]),
            D(decoded["order"]["stop_price"]),
            decoded["order"]["gtd_s"],
        ),
    )


class PublicGetSpy:
    """Actual HttpTransport seam: recorded unsigned public depth only, no network."""

    def __init__(self, bodies: tuple[bytes, ...]) -> None:
        self.bodies = bodies
        self.paths: list[str] = []
        self.accepted = 0
        self.non_get_requests = 0
        self.account_paths = 0
        self.non_allowlisted_requests = 0
        self.closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        assert not self.closed
        assert deadlines.total_ms > 0
        self.paths.append(request.path)
        self.non_get_requests += request.method is not HttpMethod.GET
        self.account_paths += "/account" in request.path
        allowed = (
            request.origin == ORIGIN
            and request.path == "/fapi/v1/depth"
            and {name for name, _ in request.query} <= {"symbol", "limit"}
            and not request.headers
        )
        if not allowed:
            self.non_allowlisted_requests += 1
            raise AssertionError("PUBLIC_GET_SPY_REFUSED")
        assert self.accepted < len(self.bodies), "unexpected extra public request"
        body = self.bodies[self.accepted]
        self.accepted += 1
        return HttpResponse(
            status=200,
            reason="OK",
            http_version="HTTP/1.1",
            headers=(("Content-Type", "application/json"),),
            body=body,
            elapsed_ms=0,
        )

    async def aclose(self) -> None:
        self.closed = True


def estimator(clock: ManualClock) -> ClockOffsetEstimator:
    exchange = ClockOffsetEstimator(clock)
    # An explicit virtual-clock zero-offset input, never a physical measurement.
    exchange.record(
        OffsetSample(
            0,
            0,
            0,
            clock.now_utc_ns(),
            clock.monotonic_ns(),
            clock.now_utc_ns() // NS_PER_MS,
        )
    )
    return exchange


async def read_frames(tape: Tape, clock: ManualClock, spy: PublicGetSpy) -> tuple[MarketFrame, ...]:
    settings = BinanceReadSettings(
        futures_origin=ORIGIN,
        connect_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        write_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        read_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        total_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ip_weight_fraction=1.0,
        ip_weight_limit_per_minute=2400,
        sync_clock_on_connect=False,
    )
    budgets = {
        HostKind.FUTURES: WeightBudget(
            clock,
            limit_per_minute=2400,
            non_protect_fraction=1.0,
        )
    }

    def clock_refused() -> None:
        raise AssertionError("an unsigned recorded public read cannot renew a refused clock")

    client = ReadClient(
        settings=settings,
        transport=spy,
        budgets=budgets,
        signer=None,
        on_clock_refused=clock_refused,
    )
    market = BinanceMarketClient(
        client,
        budgets=budgets,
        clock=clock,
        exchange_now=exchange_now_from_owned(clock, estimator(clock)),
    )
    frames = []
    for index, event in enumerate(tape.events):
        clock.advance_ns(event.available_ns - clock.now_utc_ns())
        depth = await market.fetch_depth(event.key.segment, event.key.symbol, 5)
        frames.append(
            MarketFrame(
                index,
                event.available_ns,
                tape.marks[index],
                event.price if isinstance(event, AggTradePrint) else tape.marks[index],
                tuple(LiquidityLevel(price, quantity) for price, quantity in depth.bids),
                tuple(LiquidityLevel(price, quantity) for price, quantity in depth.asks),
            )
        )
        assert depth.last_update_id == 500 + index
        assert depth.event_ms == event.exchange_ns // NS_PER_MS
    return tuple(frames)


def configured_profile(book: RiskBook, selected: QueueProfile) -> VenueProfile:
    original = neutral_profile()
    scope = VenueScope(book=book, venue_id=VenueId.BINANCE, segment=original.key.segment)
    capabilities = VenueCapabilities.model_validate({**dict(original.capabilities), "scope": scope})
    return VenueProfile.model_validate(
        {
            **dict(original),
            "profile_id": f"RECORDED-PARITY-{book.value}-{selected}",
            "capabilities": capabilities,
            "price_tick": D("0.10"),
            "minimum_notional": D(50),
            "maker_queue": QueuePolicy(selected, D(1), D("0.001")),
        }
    )


def risk_case(book: RiskBook) -> EngineCase:
    intent, inputs, limits, state, derived, policy = on_book(entry_case(), book)
    # Explicit original caller request; actual risk still selects/refuses it.
    intent = TradeIntent.model_validate({**intent.model_dump(mode="json"), "leverage_request": 2})
    return intent, inputs, limits, state, derived, policy


def dispatch(case: EngineCase, profile: VenueProfile, deadline_ns: int) -> DispatchPlan:
    intent, inputs, limits, state, derived, policy = case
    answer = decide(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D("0.001")
    assert answer.approval.target_leverage == 2
    mark = inputs.markets[0].mark
    assert mark is not None
    assert inputs.instruments[0].tick == D("0.10")
    assert inputs.instruments[0].step == D("0.001")
    assert inputs.fees[0].maker_rate == D("0.0002")
    assert inputs.fees[0].taker_rate == D("0.0005")
    plan = plan_dispatch(
        answer.approval,
        inputs.instruments[0],
        PlanFacts(
            scope=profile.capabilities.scope,
            capabilities=profile.capabilities,
            dispatch_key=DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
            role=ClientIdRole.MAN,
            revision=0,
            reference_price=D("82760.00"),
            mark_price=mark.mark_price,
            liquidation_price=answer.verdict.liq_price_estimate,
            best_opposite=D("82784.40"),
            max_slippage_bps=D(20),
            now_utc_ns=inputs.now_utc_ns,
            now_mono_ns=0,
            gtd_s=601,
            gtx_ttl_s=1,
            resting_allowed=True,
            remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
            protection_deadline_mono_ns=deadline_ns,
            liquidation_status=(
                LiquidationStatus.NONE
                if answer.verdict.liq_price_estimate is None
                else LiquidationStatus.PRICE
            ),
        ),
    )
    assert isinstance(plan, DispatchPlan), plan
    assert plan.request.price == D("82760.00")
    return plan


class RecordedInputs(Inputs):
    """Native PaperMarket inputs retain the decoded recorded prices/coordinates."""

    def load(self, frame: MarketFrame, book_id: int) -> None:
        assert len(frame.bids) == 1
        assert len(frame.asks) == 1
        self.bids = ((frame.bids[0].price, frame.bids[0].quantity),)
        self.asks = ((frame.asks[0].price, frame.asks[0].quantity),)
        self.mark = frame.mark_price
        self.contract_price = frame.contract_price
        self.book_id = book_id
        self.publish()

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        return (
            None
            if key != self.p.key
            else PaperContractPrint(
                key=key,
                price=self.contract_price,
                event_ms=self.native_ms,
                received_mono_ns=self.received,
            )
        )


@contextmanager
def paper_leg(directory: Path, clock: ManualClock, selected: QueueProfile) -> Iterator[Rig]:
    directory.mkdir()
    profile = configured_profile(RiskBook.PAPER, selected)
    inputs, waiter = RecordedInputs(profile, clock), Waiter(clock)
    market = PaperMarket(inputs, clock, estimator(clock), inputs)
    rtt = RestRttWindow()
    assert rtt.add("fapi", clock.monotonic_ns(), 0.0)  # Functional parity input, not router RTT.
    wire = PaperWire(rtt, Faults(()))
    settings = PaperSettings(
        scope=profile.capabilities.scope,
        profiles=(profile,),
        capital=(
            PaperCapital(
                key=profile.key,
                wallet=D(10000),
                isolated_collateral=D(1000),
                leverage=2,
            ),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        latency_source="MEASURED_REST_RTT",
        rest_host="fapi",
        rtt_max_age_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        market_max_age_ns=FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        impact_bps=D(0),
        queue_factor=D(1),
        fault_rate=D(0),
        seed=1,
        fill_model_version=2,
        calibration="UNCALIBRATED",
    )
    owner = WriterThread(
        paper_database_settings(
            directory,
            busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        ),
        clock,
    )
    rig = None
    try:
        repository = PaperRepository(owner)
        rig = Rig(
            owner,
            repository,
            PaperVenue(settings, market, wire, repository, Intents(), waiter),
            clock,
            inputs,
            settings,
            market,
            wire,
            waiter,
        )
        yield rig
    finally:
        (owner if rig is None else rig.owner).close()


def simulation_leg(now: int, selected: QueueProfile) -> SimExchange:
    profile = configured_profile(RiskBook.SIMULATION, selected)
    return SimExchange(
        SimSettings(
            scope=profile.capabilities.scope,
            profiles=(profile,),
            capital=(
                SimCapital(
                    key=profile.key,
                    wallet=D(10000),
                    isolated_collateral=D(1000),
                    leverage=2,
                ),
            ),
            dual_side_position=False,
            multi_assets_margin=False,
            closed_client_id_reusable=False,
        ),
        ManualClock(now),
        FaultScript(()),
    )


def engine(rig: Rig) -> PaperEngineRecord:
    saved = rig.repo.latest(rig.settings.scope)
    assert saved is not None
    assert saved.revision >= 1
    assert saved.audit_sequence >= 1
    assert saved.sequence >= 1
    return saved.transition.state.engines[0]


def economics(value: CoreSnapshot | PaperEngineRecord) -> tuple[object, ...]:
    """Compare effects across actual books without rewriting their original identities."""
    return (
        value.wallet,
        value.collateral,
        value.quantity,
        value.entry_price,
        value.leverage,
        tuple(
            (
                row.quantity,
                row.price,
                row.maker,
                row.commission,
                row.realized_pnl,
                row.utc_ns,
                row.liquidation,
                row.model_version,
                row.calibration,
            )
            for row in value.fills
        ),
        tuple(
            (
                row.amount,
                row.utc_ns,
                row.income_type,
                row.model_version,
                row.calibration,
                row.fill_count_at_income,
            )
            for row in value.income
        ),
    )


def finance_source(
    raw: EngineCase, tape: Tape, frames: tuple[MarketFrame, ...]
) -> ReferenceFinance:
    _, inputs, _, state, _, policy = raw
    assert policy.guard_origin is not None
    return ReferenceFinance(
        ReferenceFinanceInput(
            seed=VirtualAccountConfig(
                book=RiskBook.BACKTEST,
                starting_equity_usd=D(10000),
                origin=VirtualSeedOrigin(
                    key="paper.starting_equity_usd",
                    version=0,
                    source="REGISTRY_DEFAULT",
                    row_timestamp_utc_ns=None,
                    actor_kind=None,
                ),
            ),
            base=configured_profile(RiskBook.BACKTEST, "BASE"),
            stress=configured_profile(RiskBook.BACKTEST, "STRESS"),
            isolated_collateral=D(1000),
            leverage=2,
            initial_state=state,
            steps=PaperSteps(
                venues={
                    VenueId.BINANCE: VenueSteps(
                        risk_per_trade=D("0.005"),
                        daily_loss=D("0.10"),
                        drawdown=D("0.15"),
                        last_up_ns=None,
                    )
                },
                fast=GlobalSteps(fast=D("0.02"), last_up_ns=None),
            ),
            risk_policy=RiskPolicy(),
            canary=None,
            canary_source=policy.guard_origin.canary_source,
            canary_other_venues=None,
            books=tuple(
                ReferenceBook(event_order_key(event), frame, 500 + index)
                for index, (event, frame) in enumerate(zip(tape.events, frames, strict=True))
            ),
        ),
        inputs.now_utc_ns,
        source_sha256=tape.source_sha256,
        boundary_limit=100,
    )


@dataclass(frozen=True)
class WrapperSession:
    original: EngineCase
    finance: ReferenceFinance
    legs: dict[Profile, Rig]
    orders: dict[Profile, tuple[OrderRequest, AlgoRequest]]
    simulations: dict[Profile, SimExchange]
    simulation_plans: dict[Profile, DispatchPlan]
    order_terms: OrderTerms
    clock: ManualClock
    deadline_ns: int

    def checkpoint(self) -> None:
        assert self.clock.monotonic_ns() < self.deadline_ns


async def apply_paper_event(
    session: WrapperSession, event: ReplayEvent, frame: MarketFrame, index: int
) -> None:
    for rig in session.legs.values():
        assert isinstance(rig.inputs, RecordedInputs)
        rig.inputs.load(frame, 500 + index)
        await rig.venue.refresh()
        if isinstance(event, AggTradePrint):
            await rig.venue.observe_trade(
                event.key,
                CoreTrade(
                    event.seq,
                    event.exchange_ns,
                    event.price,
                    event.quantity,
                    Side.SELL if event.buyer_maker else Side.BUY,
                    event.trade_id,
                ),
            )
        elif isinstance(event, FundingSettled):
            row = await rig.venue.funding(
                event.key,
                event.digest(),
                event.rate,
                utc_ns=event.exchange_ns,
            )
            assert row.amount == D("-0.008276")
        session.checkpoint()


def apply_simulation_event(
    session: WrapperSession, event: ReplayEvent, frame: MarketFrame, index: int
) -> None:
    for exchange in session.simulations.values():
        session.checkpoint()
        assert exchange.scope.book is RiskBook.SIMULATION
        exchange.observe(event.key, frame, book_sequence=500 + index)
        if isinstance(event, AggTradePrint):
            exchange.observe_trade(
                event.key,
                CoreTrade(
                    event.seq,
                    event.exchange_ns,
                    event.price,
                    event.quantity,
                    Side.SELL if event.buyer_maker else Side.BUY,
                    event.trade_id,
                ),
                available_ns=event.available_ns,
            )
        elif isinstance(event, FundingSettled):
            income = exchange.funding(
                event.key, event.digest(), event.rate, utc_ns=event.exchange_ns
            )
            assert income.amount == D("-0.008276")
            assert income.scope == exchange.scope
        assert exchange.clock.now_utc_ns() == event.available_ns
        assert exchange.clock.monotonic_ns() == session.clock.monotonic_ns()


def synthetic_paper_requests(
    profile: VenueProfile, terms: OrderTerms, now: int
) -> tuple[OrderRequest, AlgoRequest]:
    """Build the native P5 public synthetic API; no approved request is converted."""
    primary = DispatchKey("ti_" + "0" * 25 + "1", DispatchPurpose.PRIMARY, 0, 0)
    stop = DispatchKey(primary.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)
    request = OrderRequest(
        scope=profile.capabilities.scope,
        key=profile.key,
        dispatch_key=primary,
        envelope=None,
        client_id=client_id(primary, ClientIdRole.MAN, BookLetter.PAPER, profile.key.segment, 0),
        side=Side.BUY,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=OrderKind.LIMIT,
        quantity=terms.quantity,
        price=terms.entry_price,
        tif=TimeInForce.GTD,
        good_till_date_ms=(now // 1_000_000_000 + terms.gtd_s) * 1000,
        reduce_only=False,
    )
    protection = AlgoRequest(
        scope=profile.capabilities.scope,
        key=profile.key,
        dispatch_key=stop,
        envelope=None,
        client_id=client_id(stop, ClientIdRole.STP, BookLetter.PAPER, profile.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=terms.stop_price,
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
    return request, protection


async def assert_original_envelope_refused(session: WrapperSession, rig: Rig) -> None:
    """Native PAPER risk dispatch still needs its original economic Source, never a DATA ACK."""
    plan = dispatch(risk_case(RiskBook.PAPER), rig.settings.profiles[0], session.deadline_ns)
    assert plan.request.envelope is not None
    before = rig.repo.latest(rig.settings.scope)
    assert before is not None
    with pytest.raises(ValueError, match="Paper cannot accept a LIVE envelope"):
        await rig.venue.submit_order(
            DispatchToken(plan.request.dispatch_key), plan.request, deadline_ns=session.deadline_ns
        )
    after = rig.repo.latest(rig.settings.scope)
    assert after is not None
    assert after.revision == before.revision
    assert encode_transition(after.transition) == encode_transition(before.transition)


async def start_entries(session: WrapperSession) -> None:
    intent, inputs, limits, _, derived, policy = session.original
    for selected, rig in session.legs.items():
        projected, current, current_policy = session.finance.prepare(
            selected,
            inputs,
            policy,
            RiskObservation(now_ns=inputs.now_utc_ns, equity=D(10000)),
        )
        original_case = (intent, projected, limits, current, derived, current_policy)
        profile = (
            session.finance.original.base
            if selected is Profile.BASE
            else session.finance.original.stress
        )
        reference_plan = dispatch(original_case, profile, session.deadline_ns)
        answer = decide(intent, projected, limits, current, derived, current_policy)
        accepted = session.finance.accept(
            selected, intent, projected, current_policy, answer, reference_plan
        )
        assert accepted is not None
        assert not accepted.fills
        await assert_original_envelope_refused(session, rig)
        paper_order, protection = synthetic_paper_requests(
            rig.settings.profiles[0],
            session.order_terms,
            inputs.now_utc_ns,
        )
        session.orders[selected] = paper_order, protection
        assert reference_plan.request.quantity == paper_order.quantity
        assert reference_plan.request.price == paper_order.price
        assert reference_plan.request.good_till_date_ms == paper_order.good_till_date_ms
        assert reference_plan.protection.stop.trigger_price == protection.trigger_price
        reply = await rig.venue.submit_order(
            DispatchToken(paper_order.dispatch_key),
            paper_order,
            deadline_ns=session.deadline_ns,
        )
        assert reply.outcome.data_trustworthy
        assert engine(rig).quantity == 0


async def start_simulation_entries(session: WrapperSession) -> None:
    for selected, exchange in session.simulations.items():
        plan = dispatch(
            risk_case(RiskBook.SIMULATION), exchange.settings.profiles[0], session.deadline_ns
        )
        assert plan.approved.book is RiskBook.SIMULATION
        assert plan.request.envelope is not None
        assert plan.request.scope == exchange.scope
        assert plan.protection.stop.envelope is not None
        assert plan.protection.stop.scope == exchange.scope
        assert plan.request.quantity == session.order_terms.quantity
        assert plan.request.price == session.order_terms.entry_price
        assert plan.protection.stop.trigger_price == session.order_terms.stop_price
        assert plan.request.good_till_date_ms == session.orders[selected][0].good_till_date_ms
        session.simulation_plans[selected] = plan
        reply = await exchange.submit_order(
            DispatchToken(plan.request.dispatch_key),
            plan.request,
            deadline_ns=session.deadline_ns,
        )
        assert reply.outcome.data_trustworthy
        assert reply.snapshot is not None
        assert reply.snapshot.scope.book is RiskBook.SIMULATION
        assert reply.snapshot.executed_quantity == 0
        session.checkpoint()


async def protect_simulation_entries(session: WrapperSession) -> None:
    for selected, exchange in session.simulations.items():
        plan = session.simulation_plans[selected]
        entry = await exchange.order_by_client_id(
            plan.request.key, plan.request.client_id, deadline_ns=session.deadline_ns
        )
        assert entry.outcome.data_trustworthy
        assert entry.snapshot is not None
        assert entry.snapshot.executed_quantity == D("0.001")
        stop = plan.protection.stop
        reply = await exchange.submit_algo(
            DispatchToken(stop.dispatch_key), stop, deadline_ns=session.deadline_ns
        )
        assert reply.outcome.data_trustworthy
        assert reply.snapshot is not None
        assert reply.snapshot.scope.book is RiskBook.SIMULATION
        session.checkpoint()


async def protect_entries(session: WrapperSession) -> None:
    for selected, rig in session.legs.items():
        assert engine(rig).quantity == D("0.001")
        protection = session.orders[selected][1]
        reply = await rig.venue.submit_algo(
            DispatchToken(protection.dispatch_key),
            protection,
            deadline_ns=session.deadline_ns,
        )
        assert reply.outcome.data_trustworthy


def restore_exposed(session: WrapperSession) -> None:
    for rig in session.legs.values():
        before = rig.repo.latest(rig.settings.scope)
        assert before is not None
        assert engine(rig).quantity == D("0.001")
        rig.restart()
        restored = rig.repo.latest(rig.settings.scope)
        assert restored is not None
        assert encode_transition(restored.transition) == encode_transition(before.transition)
        assert restored.audit_sequence == before.audit_sequence


def assert_wrappers(session: WrapperSession) -> None:
    for result in session.finance.snapshots():
        assert result.engine.profile.capabilities.scope.book is RiskBook.BACKTEST
        assert (
            engine(session.legs[result.profile]).profile.capabilities.scope.book is RiskBook.PAPER
        )
        assert economics(result.engine) == economics(engine(session.legs[result.profile]))


async def assert_simulation_traces(session: WrapperSession) -> None:
    for selected, exchange in session.simulations.items():
        actual = engine(session.legs[selected])
        since_ms = session.original[1].now_utc_ns // NS_PER_MS
        until_ms = exchange.clock.now_utc_ns() // NS_PER_MS
        positions = await exchange.positions(actual.profile.key, deadline_ns=session.deadline_ns)
        balances = await exchange.balances(deadline_ns=session.deadline_ns)
        fills = await exchange.fills_since(
            actual.profile.key, since_ms, until_ms=until_ms, deadline_ns=session.deadline_ns
        )
        income = await exchange.income_window(since_ms, until_ms, deadline_ns=session.deadline_ns)
        assert all(reply.outcome.data_trustworthy for reply in (positions, balances, fills, income))
        assert positions.snapshot is not None
        assert balances.snapshot is not None
        assert fills.snapshot is not None
        assert income.snapshot is not None
        (position,), (balance,) = positions.snapshot, balances.snapshot
        assert position.scope == balance.scope == exchange.scope
        assert position.key == actual.profile.key
        assert balance.asset == "USDT"
        assert position.signed_quantity == actual.quantity
        assert position.entry_price == actual.entry_price
        assert position.leverage == actual.leverage
        assert balance.wallet_balance == actual.wallet
        assert all(row.scope == exchange.scope for row in fills.snapshot)
        assert all(row.scope == exchange.scope for row in income.snapshot)
        assert tuple(
            (
                row.quantity,
                row.price,
                row.commission,
                row.realized_pnl,
                row.event_time_ms,
            )
            for row in fills.snapshot
        ) == tuple(
            (row.quantity, row.price, row.commission, row.realized_pnl, row.utc_ns // NS_PER_MS)
            for row in actual.fills
        )
        assert tuple(
            (row.transaction_id, row.amount, row.income_type, row.event_time_ms)
            for row in income.snapshot
        ) == tuple(
            (row.transaction_id, row.amount, row.income_type, row.utc_ns // NS_PER_MS)
            for row in actual.income
        )
        session.checkpoint()


async def assert_simulation_final_oracle(session: WrapperSession, funding: ReplayEvent) -> None:
    # Independent recorded quantities/rates, with no financial helper or Core read.
    entry_fee = Fraction("0.001") * Fraction("82760") * Fraction("0.0002")
    exit_fee = Fraction("0.001") * Fraction("81499.9") * Fraction("0.0005")
    funding_cash = -Fraction("0.001") * Fraction("82760") * Fraction("0.0001")
    pnl = Fraction("0.001") * (Fraction("81499.9") - Fraction("82760"))
    expected_wallet = Fraction(10000) + pnl + funding_cash - entry_fee - exit_fee
    for selected, exchange in session.simulations.items():
        plan = session.simulation_plans[selected]
        since_ms = session.original[1].now_utc_ns // NS_PER_MS
        until_ms = exchange.clock.now_utc_ns() // NS_PER_MS
        balances = await exchange.balances(deadline_ns=session.deadline_ns)
        fills = await exchange.fills_since(
            plan.request.key, since_ms, until_ms=until_ms, deadline_ns=session.deadline_ns
        )
        income = await exchange.income_window(since_ms, until_ms, deadline_ns=session.deadline_ns)
        stop = await exchange.algo_by_client_id(
            plan.request.key,
            plan.protection.stop.client_id,
            deadline_ns=session.deadline_ns,
        )
        assert all(reply.outcome.data_trustworthy for reply in (balances, fills, income, stop))
        assert balances.snapshot is not None
        assert fills.snapshot is not None
        assert income.snapshot is not None
        assert stop.snapshot is not None
        (balance,) = balances.snapshot
        entry, closing = fills.snapshot
        (funded,) = income.snapshot
        assert entry.commission is not None
        assert closing.commission is not None
        assert closing.realized_pnl is not None
        assert Fraction(entry.commission) == entry_fee
        assert Fraction(closing.commission) == exit_fee
        assert Fraction(closing.realized_pnl) == pnl
        assert Fraction(funded.amount) == funding_cash
        assert funded.transaction_id == funding.digest()
        assert Fraction(balance.wallet_balance) == expected_wallet
        assert stop.snapshot.status is AlgoStatus.TRIGGERED
        assert stop.snapshot.child_order_id is not None
        assert [call.operation for call in exchange.log] == ["submit_order", "submit_algo"]
        assert all(call.executed for call in exchange.log)
        assert exchange.faults.remaining == ()
        session.checkpoint()


def project_closed_accounts(session: WrapperSession, frame: MarketFrame) -> None:
    """Exercise the real financial consumer's post-fill/funding FAST/account projection."""
    _, inputs, _, _, _, policy = session.original
    original_mark = inputs.markets[0].mark
    assert original_mark is not None
    mark = original_mark.model_copy(
        update={
            "mark_price": frame.mark_price,
            "index_price": frame.mark_price,
            "as_of_utc_ns": frame.utc_ns,
        }
    )
    market = inputs.markets[0].model_copy(
        update={
            "mark": mark,
            "last_price": frame.contract_price,
            "last_price_as_of_utc_ns": frame.utc_ns,
        }
    )
    current_inputs = inputs.model_copy(update={"now_utc_ns": frame.utc_ns, "markets": (market,)})
    for original in session.finance.snapshots():
        assert original.engine.quantity == 0
        session.finance.prepare(
            original.profile,
            current_inputs,
            policy,
            RiskObservation(
                now_ns=frame.utc_ns,
                equity=original.engine.wallet,
                closed_equity=original.engine.wallet,
            ),
        )


def assert_final_accounts(session: WrapperSession, funding: ReplayEvent) -> None:
    # Independent tape/declared-rate oracle, not either wrapper's financial helpers.
    quantity = Fraction("0.001")
    entry_fee = quantity * Fraction("82760") * Fraction("0.0002")
    exit_fee = quantity * Fraction("81499.9") * Fraction("0.0005")
    funding_cash = -quantity * Fraction("82760") * Fraction("0.0001")
    pnl = quantity * (Fraction("81499.9") - Fraction("82760"))
    expected_wallet = Fraction(10000) + pnl + funding_cash - entry_fee - exit_fee
    for original in session.finance.snapshots():
        rig = session.legs[original.profile]
        actual = engine(rig)
        assert actual.quantity == 0
        assert actual.entry_price is None
        assert len(actual.fills) == 2
        assert len(actual.income) == 1
        assert Fraction(actual.fills[0].commission) == entry_fee
        assert Fraction(actual.fills[1].commission) == exit_fee
        assert Fraction(actual.fills[1].realized_pnl) == pnl
        assert Fraction(actual.wallet) == expected_wallet
        assert actual.income[0].fill_count_at_income == 1
        assert actual.algos[0].status is AlgoStatus.TRIGGERED
        assert actual.algos[0].child_order_id is not None
        assert all(
            row.model_version == 2 and row.calibration == "UNCALIBRATED"
            for row in (*actual.fills, *actual.income)
        )
        last = rig.repo.latest(rig.settings.scope)
        assert last is not None
        assert last.transition.wire_fault == "NONE"
        rig.restart()
        assert economics(engine(rig)) == economics(actual)
        assert engine(rig).income[0].transaction_id == funding.digest()
        assert len(original.accepted) == 1
        assert session.finance.position(original.profile).quantity == 0
        assert original.decision_account is not None
        assert Fraction(original.decision_account.pools[0].wallet_balance) == expected_wallet
        assert Fraction(original.state.ledger.equity) == expected_wallet
        assert original.fast_projection is not None


async def run_wrappers(directory: Path) -> None:
    raw = risk_case(RiskBook.BACKTEST)
    inputs = raw[1]
    profile = configured_profile(RiskBook.BACKTEST, "BASE")
    tape = recorded_tape(
        directory / "recorded-stream.json", inputs.now_utc_ns, profile.key, profile.family
    )
    source_clock, clock = ManualClock(inputs.now_utc_ns), ManualClock(inputs.now_utc_ns)
    spy = PublicGetSpy(tape.depth_bodies)
    try:
        frames = await read_frames(tape, source_clock, spy)
        assert source_clock.now_utc_ns() == inputs.now_utc_ns + 3 * NS_PER_MS
        finance = finance_source(raw, tape, frames)
        deadline_ns = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        with ExitStack() as resources:
            legs = {
                Profile.BASE: resources.enter_context(paper_leg(directory / "base", clock, "BASE")),
                Profile.STRESS: resources.enter_context(
                    paper_leg(directory / "stress", clock, "STRESS")
                ),
            }
            simulations = {
                Profile.BASE: simulation_leg(inputs.now_utc_ns, "BASE"),
                Profile.STRESS: simulation_leg(inputs.now_utc_ns, "STRESS"),
            }
            session = WrapperSession(
                raw, finance, legs, {}, simulations, {}, tape.order, clock, deadline_ns
            )
            for index, (event, frame) in enumerate(zip(tape.events, frames, strict=True)):
                session.checkpoint()
                clock.advance_ns(event.available_ns - clock.now_utc_ns())
                finance.ingest(event, checkpoint=session.checkpoint)
                await apply_paper_event(session, event, frame, index)
                apply_simulation_event(session, event, frame, index)
                if index == 0:
                    await start_entries(session)
                    await start_simulation_entries(session)
                elif index == 1:
                    await protect_entries(session)
                    await protect_simulation_entries(session)
                elif index == 2:
                    restore_exposed(session)
                assert_wrappers(session)
                await assert_simulation_traces(session)
            finance.finish()
            project_closed_accounts(session, frames[-1])
            assert_final_accounts(session, tape.events[2])
            await assert_simulation_final_oracle(session, tape.events[2])
        assert spy.accepted == 4
        assert len(spy.paths) == 4
        assert spy.non_get_requests == spy.account_paths == spy.non_allowlisted_requests == 0
    finally:
        await spy.aclose()
    assert spy.closed


def test_recorded_reference_finance_and_full_paper_wrappers_reopen_with_zero_faults(
    tmp_path: Path,
) -> None:
    asyncio.run(run_wrappers(tmp_path))


@pytest.mark.parametrize(
    "path", ["/fapi/v2/account", "/fapi/v1/order", "/sapi/v1/account/apiRestrictions"]
)
def test_transport_spy_refuses_private_and_non_allowlisted_gets(path: str) -> None:
    spy = PublicGetSpy((b"{}",))
    deadlines = Deadlines(
        connect_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        write_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        read_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        total_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )

    async def refused() -> None:
        try:
            with pytest.raises(AssertionError, match="PUBLIC_GET_SPY_REFUSED"):
                await spy.send(HttpRequest(origin=ORIGIN, path=path), deadlines)
            assert spy.accepted == 0
            assert spy.non_allowlisted_requests == 1
            assert spy.paths == [path]
        finally:
            await spy.aclose()

    asyncio.run(refused())


def test_non_get_is_refused_by_original_transport_request_constructor() -> None:
    with pytest.raises(ValidationError):
        HttpRequest.model_validate({"origin": ORIGIN, "path": "/fapi/v1/depth", "method": "POST"})
