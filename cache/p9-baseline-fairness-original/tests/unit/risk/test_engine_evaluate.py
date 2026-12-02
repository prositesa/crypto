"""RiskEngine.evaluate: the per-book lock, the record before the answer, INV-20 and RK-T06.

Task R11-C7 (P4:1121-1128, 1146-1151; INV-20; claude-completion PLAN.md:276-331). Every test
runs the real kernel (L0 evaluate and verify_approval), the real memory repository and its audit
tap. The providers are declared read-only doubles that serve the stored ledger's own
reservations at the stamp they are given, as the production RiskCollector does; one test drives
the RiskCollector itself. The RK-T06 oracle is written from the policy's ceiling and guard facts
and the committed ledger alone, in Fraction, and calls no engine or kernel helper.

Multi-venue task MV14c adds RK-T06's variant on a book of three venues (MVP-1 of
.cache/mv-design/PLAN.md task MV14): 20 entries on each of Binance, Bybit and OKX, judged
with the AGGREGATE scope against the Fraction oracle of ``strategies.oracle_rows``, and gathered
through the engine under the book's one admission lock.
"""

import asyncio
import math
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from typing import Any

import pytest

from tests.unit.risk.engine_support import entry_case, management_case
from tests.unit.risk.fakes import (
    CountingReservationIds,
    FakeOperatingReader,
    FixedClock,
    TapSpy,
    venue_sources_of,
)
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec, flat_table
from tests.unit.risk.input_support import NOW_UTC_NS, make_position
from tests.unit.risk.strategies import (
    MvVenue,
    MvWorld,
    mv_policy,
    mv_world,
    oracle_equity,
    oracle_excess,
    oracle_rows,
    oracle_unit,
)
from tests.unit.risk.test_engine_app import _hold_case
from tests.unit.risk.test_engine_rules import protective
from tests.unit.risk.test_memory_store import _case, _unit
from trader.risk import engine as engine_module
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.engine import (
    AuditFailure,
    DerivedReservationIds,
    EmergencyJournalSink,
    MemoryEmergencyJournal,
    PreviewPacket,
    ReservationIds,
    RiskEngine,
)
from trader.risk.inputs import GuardSources, PolicyTerms, RepositoryClock, RiskCollector
from trader.risk.memory_store import (
    AdmissionStamp,
    CashBudgetRejected,
    Committed,
    EvaluationRequest,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedDecision,
    Stale,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import (
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    VenueSteps,
)
from trader_domain.guard_wire import encode as wire_encode
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    classify_effect,
    decide,
    evaluate,
)
from trader_domain.risk_inputs import (
    CanaryOtherVenues,
    CanarySource,
    DepthSample,
    GuardLeverageBound,
    GuardOrigin,
    ReservationView,
    RiskInputs,
)
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import AuditSink, AuditWriteError, GateAnswer, GuardUnavailable
from trader_domain.risk_records import (
    GENESIS_HASH,
    ChainedRecord,
    RiskCheckRecord,
    RiskStateRecord,
    content_hash,
    plain_object,
    verify_chain,
)
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import ReservationLedger, empty_ledger, reservation_views
from trader_domain.risk_state import RiskState, StateStatus
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.virtual_account import VirtualAccountConfig, VirtualSeedOrigin

D = Decimal
RELEASE = "e" * 64  # Synthetic explicit release reference, not a measured release.
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
COINS = tuple(f"C{chr(ord('A') + index)}" for index in range(20))
ENTRY_SHARE = D("0.2")  # each RK-T06 entry asks this share of the equity in notional
GUARD_STEP = D(".005")  # the SIMULATION paper guard's per-trade step (one budget per venue)
MONEY = Fraction(1, 10**8)  # the USD grid every fence amount is rounded up to (risk_ceilings)
OWNED_MS = NOW_UTC_NS // 1_000_000  # the exchange time a probed owned clock is given


class _NoClockProbe:
    """These fixtures never collect new exchange-time evidence."""

    async def server_time_ms(self) -> int:
        raise AssertionError("an evaluate fixture must not probe a time source")


@dataclass(frozen=True, slots=True)
class _ServerTime:
    """A time source answering one fixed exchange time (milliseconds)."""

    ms: int

    async def server_time_ms(self) -> int:
        return self.ms


def _clock_config(server_ms: int | None = None) -> OwnedClockConfig:
    """The repository's owned clock; with ``server_ms`` its probe answers that exchange time."""
    return OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(sample_count=1),
        clock=ManualClock(1_700_000_000_000_000_000),
        time_source=_NoClockProbe() if server_ms is None else _ServerTime(server_ms),
    )


@dataclass(frozen=True, slots=True)
class World:
    """The facts one provider serves for one book; ``bounds`` holds each instrument's own
    leverage bound (by symbol); a symbol without one keeps the policy's bound."""

    intents: tuple[TradeIntent, ...]
    inputs: RiskInputs
    limits: RiskLimitSet
    state: RiskState
    derived: DerivedInputs
    policy: EvaluationPolicy
    bounds: Mapping[str, GuardLeverageBound]

    def policy_of(self, intent: TradeIntent) -> EvaluationPolicy:
        bound = self.bounds.get(intent.symbol)
        return self.policy if bound is None else replace(self.policy, guard_leverage=bound)


def _world(case: FamilyCase, *intents: TradeIntent) -> World:
    return World((case[0], *intents), case[1], case[2], case[3], case[4], case[5], {})


def _simulation_world(count: int, *, fraction: Decimal = ENTRY_SHARE) -> World:
    """``count`` USD-M perpetuals at 100 on a flat 10,000 USD SIMULATION book with its own paper
    guard; one ENTER_LONG per coin asking ``fraction`` of the equity in notional, stop at 99."""
    coins = COINS[:count]
    specs = tuple(family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in coins)
    intent, inputs, limits, _, derived, policy = family_case(
        specs[0],
        price=D(100),
        notional=D(10_000) * fraction,
        extra_specs=specs[1:],
        prices=dict.fromkeys(coins, D(100)),
    )
    book = RiskBook.SIMULATION
    assert policy.ceiling is not None
    guard, origin = paper_guard_snapshot(
        PaperAccount(
            book=book,
            as_of_ns=NOW_UTC_NS,
            facts_seq=1,
            venues=(
                PaperVenueAccount(
                    venue=VenueId.BINANCE,
                    pools=(
                        PaperPool(
                            pool_id="USD_M:USDT",
                            wallet_balance=D(10_000),
                            margin_balance=D(10_000),
                            usd_price=D(1),
                        ),
                    ),
                    positions=(),
                    pending_entries=(),
                    day_start_equity_usd=D(10_000),
                    hwm_nav=D(1),
                    nav_units=D(10_000),
                    reference_capital_usd=D(10_000),
                    fast_realized_pnl_usd=D(0),
                    realized_day_pnl_usd=D(0),
                    total_hwm_nav=D(1),
                ),
            ),
        ),
        policy.ceiling,
        PaperSteps(
            venues={
                VenueId.BINANCE: VenueSteps(
                    risk_per_trade=GUARD_STEP,
                    daily_loss=D(".1"),
                    drawdown=D(".15"),
                    last_up_ns=None,
                )
            },
            fast=GlobalSteps(fast=D(".02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    document = plain_object(intent)
    intents = tuple(
        TradeIntent.model_validate(
            {
                **document,
                "book": book.value,
                "symbol": spec.symbol,
                "reference_symbol": f"{spec.base_asset}USDT",
            }
        )
        for spec in specs
    )
    bounds = {
        spec.symbol: GuardLeverageBound(
            symbol=spec.symbol,
            venue=spec.venue,
            m_eff=D(".005"),
            max_leverage=50,
            bracket_sha256=canonical_sha256(flat_table(spec).model_dump()),
            as_of_utc_ns=NOW_UTC_NS,
        )
        for spec in specs
    }
    state = RiskState.start(
        book=book,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=False,
        now_ns=NOW_UTC_NS,
    )
    return World(
        intents,
        inputs.model_copy(update={"book": book}),
        limits,
        state,
        derived,
        replace(policy, guard=guard, guard_origin=origin),
        bounds,
    )


def _close_world(
    book: RiskBook = RiskBook.PAPER, *, durable: bool = False, action: str = "CLOSE"
) -> World:
    """The one-coin entry case with its BTCUSDT long held (stop 81,000): intents ``action`` (a
    reduction; MOVE_PROTECTION tightens the stop to 81,518.60), then ENTER_LONG."""
    intent, inputs, limits, _, derived, policy = entry_case()
    held = make_position(stop_price=D(81000))
    account = inputs.accounts[0].model_copy(update={"positions": (held,)})
    close = protective(action)
    intents = tuple(
        TradeIntent.model_validate({**plain_object(item), "book": book.value})
        for item in (close, intent)
    )
    state = RiskState.start(
        book=book,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=durable,
        now_ns=NOW_UTC_NS,
    )
    inputs = inputs.model_copy(update={"book": book, "accounts": (account,)})
    return World(intents, inputs, limits, state, derived, policy, {})


@dataclass
class Source:
    """Declared read-only provider over one world. Like RiskCollector it serves the stored
    ledger's own reservations at collection time and each candidate's own leverage bound; it
    yields once first, so gathered evaluations interleave. It counts collections per intent.
    ``fail_once`` runs at the next collection, which then raises; each collection runs the
    first action left in ``during`` and still answers; ``queued`` inputs are served, in order,
    before the world's own."""

    world: World
    repository: MemoryRiskRepository
    calls: Counter[str] = field(default_factory=Counter)
    fail_once: Callable[[], None] | None = None
    during: list[Callable[[], None]] = field(default_factory=list)
    queued: list[RiskInputs] = field(default_factory=list)

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        self.calls[intent.intent_id] += 1
        await asyncio.sleep(0)
        if self.fail_once is not None:
            action, self.fail_once = self.fail_once, None
            action()
            raise ValueError("private-marker: the provider failed")
        if self.during:
            self.during.pop(0)()
        snapshot = self.repository.read(intent.book)
        assert snapshot is not None
        views = reservation_views(snapshot.ledger).views
        inputs = self.queued.pop(0) if self.queued else self.world.inputs
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=inputs.model_copy(update={"reservations": views}),
            limits=self.world.limits,
            policy=self.world.policy_of(intent),
            derived=self.world.derived,
            stage_a=None,
        )


@dataclass
class Rig:
    world: World
    repository: MemoryRiskRepository
    source: Source
    engine: RiskEngine
    ids: CountingReservationIds
    journal: MemoryEmergencyJournal
    tap: TapSpy


def _rig(
    world: World,
    *,
    tap: TapSpy | None = None,
    ledger: ReservationLedger | None = None,
    release: str | None = RELEASE,
    journal: EmergencyJournalSink | None = None,
    owned_ms: int | None = None,
) -> Rig:
    """``owned_ms``: the repository's owned clock is probed once at that exchange time, so it
    has a usable corrected time (RepositoryClock); without it the owned clock has none."""
    spy = TapSpy() if tap is None else tap
    repository = MemoryRiskRepository(
        states=(world.state,),
        ledgers=(empty_ledger(world.state.book) if ledger is None else ledger,),
        clock_config=_clock_config(owned_ms),
        audit_tap=spy,
    )
    if owned_ms is not None:
        asyncio.run(repository.clock_source().probe_once())
    source = Source(world, repository)
    ids = CountingReservationIds()
    memory = MemoryEmergencyJournal()
    engine = RiskEngine(
        repository,
        source,
        reservation_ids=ids,
        journal=memory if journal is None else journal,
        release_sha256=release,
    )
    return Rig(world, repository, source, engine, ids, memory, spy)


def _committed(repository: MemoryRiskRepository, intent: TradeIntent) -> GateAnswer:
    receipt = repository.lookup(EvaluationRequest(intent))
    assert receipt is not None
    return receipt.answer


def _codes(answer: GateAnswer) -> tuple[RiskCode, ...]:
    return answer.verdict.reason_codes


def _same_record(record: ChainedRecord, answer: GateAnswer) -> bool:
    return type(record) is RiskCheckRecord and canonical_bytes(record.verdict) == canonical_bytes(
        answer.verdict.to_record()
    )


def _cites(record: ChainedRecord, policy: EvaluationPolicy) -> bool:
    """``record`` cites the policy's ceiling set, the hash of its guard facts' wire bytes and
    their sequence (PLAN.md:310, the v2 context's references)."""
    ceiling, guard = policy.ceiling, policy.guard
    assert ceiling is not None
    assert guard is not None
    return (
        type(record) is RiskCheckRecord
        and record.ceiling_set_sha256 == ceiling.sha256
        and record.guard_facts_sha256 == sha256(wire_encode(guard)).hexdigest()
        and record.facts_seq == guard.facts_seq
    )


def _fence_charge(
    quantity: Fraction, entry: Fraction, stop: Fraction, policy: EvaluationPolicy
) -> Fraction:
    """The per-trade fence charge of one linear leg, written here from the fence's own terms
    (risk_ceilings G6): the loss from entry to stop, the fee of both fills at the ceiling's
    f_v and the stop's slippage allowance, rounded UP to the money grid. Every RK-T06 rate of
    funding is zero, so the funding term is zero (asserted by the test)."""
    ceiling = policy.ceiling
    assert ceiling is not None
    fee = Fraction(ceiling.f_v[VenueId.BINANCE])
    slip = Fraction(ceiling.slippage_allowance)
    loss = quantity * (abs(entry - stop) + fee * (entry + stop) + slip * stop)
    return math.ceil(loss / MONEY) * MONEY


def _fence_budget(policy: EvaluationPolicy) -> Fraction:
    """The book venue's per-trade fence budget for its undispatched entries together: the lower
    of the ceiling's RISK_PER_TRADE and the guard's step, of the guard's equity, less the fence
    margin."""
    ceiling, guard = policy.ceiling, policy.guard
    assert ceiling is not None
    assert guard is not None
    facts = guard.venues[VenueId.BINANCE]
    cap = ceiling.values[CeilingKey.RISK_PER_TRADE]
    assert isinstance(cap, Decimal)
    share = min(Fraction(cap), Fraction(facts.steps.risk_per_trade))
    return share * Fraction(facts.equity_guard_usd) * (1 - Fraction(policy.fence_margin))


# --- RK-T06 (P4:1146) ---------------------------------------------------------------------------


def test_rk_t06_twenty_gathered_entries_never_jointly_breach_and_each_commits_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """20 SIMULATION entries, each APPROVED alone, jointly ask far more than the paper guard's
    per-trade fence admits for the book's undispatched entries, and more positions than the
    count cap. Gathered under the book lock, every decision collects and commits exactly once.
    The oracle charges each committed reservation by the fence's own terms, from the ceiling
    and the guard facts alone, in Fraction and rounded up: the sum stays within the budget,
    and the budget left is less than the charge of one quantity step, so that cap binds."""
    world = _simulation_world(len(COINS))
    limits, policy = world.limits, world.policy
    assert all(not sample.predicted_rate and not sample.last_rate for sample in policy.funding)
    alone = [
        evaluate(
            intent,
            world.inputs,
            limits,
            world.state,
            world.derived,
            replace(world.policy_of(intent), dry_run=True),
        )
        for intent in world.intents
    ]
    assert all(answer.verdict.decision in APPROVED for answer in alone)
    budget = _fence_budget(policy)
    assert budget == Fraction(GUARD_STEP) * 10_000 * (1 - Fraction(policy.fence_margin))
    entry, stop = Fraction(100), Fraction(99)  # every entry of the world, at its stop
    demand = sum(
        (
            _fence_charge(Fraction(answer.verdict.approved_quantity or 0), entry, stop, policy)
            for answer in alone
        ),
        Fraction(0),
    )
    assert demand > 2 * budget
    assert len(alone) > limits.max_open_positions
    rig = _rig(world)
    commits: Counter[str] = Counter()
    commit = rig.repository.commit

    def spy(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        commits[unit.request.intent.intent_id] += 1
        return commit(unit)

    monkeypatch.setattr(rig.repository, "commit", spy)

    async def run() -> list[GateAnswer]:
        return await asyncio.gather(*(rig.engine.evaluate(intent) for intent in world.intents))

    answers = asyncio.run(run())
    once = Counter({intent.intent_id: 1 for intent in world.intents})
    assert commits == once
    assert rig.source.calls == once
    decisions = Counter(answer.verdict.decision for answer in answers)
    assert decisions[VerdictDecision.REJECTED] > 0
    assert sum(decisions[decision] for decision in APPROVED) > 1
    for intent, answer in zip(world.intents, answers, strict=True):
        assert RiskCode.CALC_FAILURE not in _codes(answer)
        assert RiskCode.AUDIT_WRITE_FAILED not in _codes(answer)
        assert _committed(rig.repository, intent) == answer
    verify_chain(rig.tap.records, start=GENESIS_HASH)
    assert len(rig.tap.records) == len(world.intents)
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert snapshot.stamp.audit_head == rig.tap.records[-1].record_hash
    # The oracle: the committed reservations alone, in exact arithmetic.
    live = [item.spec.original for item in snapshot.ledger.items if item.expired_at_ns is None]
    granted = {
        answer.approval.reservation_id: answer.approval.quantity
        for answer in answers
        if answer.approval is not None
    }
    assert {row.reservation_id: row.quantity for row in live} == granted
    assert all(not row.dispatched for row in live)
    assert len(live) <= limits.max_open_positions
    charged = sum(
        (
            _fence_charge(
                Fraction(row.quantity), Fraction(row.entry_price), Fraction(row.stop_price), policy
            )
            for row in live
        ),
        Fraction(0),
    )
    assert charged <= budget
    specs = [world.inputs.instrument(row.key) for row in live]
    steps = [Fraction(spec.step) for spec in specs if spec is not None]
    assert len(steps) == len(live)
    assert budget - charged < min(_fence_charge(step, entry, stop, policy) for step in steps)


# --- RK-T06 on three venues (multi-venue task MV14c: MVP-1's variant) ---------------------------

_MV_RK_VENUES = (
    MvVenue(VenueId.BINANCE, D(10_000)),
    MvVenue(VenueId.BYBIT, D(10_000)),
    MvVenue(VenueId.OKX, D(10_000)),
)
_MV_RK_LISTED = {
    VenueId.BINANCE: COINS,
    VenueId.BYBIT: (*COINS[7:], *COINS[:7]),
    VenueId.OKX: (*COINS[14:], *COINS[:14]),
}
"""RK-T06's 60 entries: 20 on each venue, with the same coins ordered differently so the first
entries can reserve on all three venues before another venue asks for a held coin."""
_MV_RK_REQUEST_BP = int(ENTRY_SHARE * 10_000)


def _mv_rk_world() -> MvWorld:
    """The flat 10,000 USD PAPER account of each venue, with the listed instruments only."""
    return mv_world(_MV_RK_VENUES, coins=COINS, listed=_MV_RK_LISTED)


def _mv_rk_order() -> list[tuple[VenueId, str]]:
    """The entries in the order the gathered evaluations reach the book's one admission lock:
    the venues in turn, each through its own listed coins."""
    queues = {venue: list(coins) for venue, coins in _MV_RK_LISTED.items()}
    order: list[tuple[VenueId, str]] = []
    while any(queues.values()):
        order.extend((venue, queue.pop(0)) for venue, queue in queues.items() if queue)
    return order


def _mv_rk_reservation(index: int, answer: GateAnswer, inputs: RiskInputs) -> ReservationView:
    """The reservation the ledger holds for an approved entry, as the reservation factory maps
    one (trader.risk.reservations): the approval's intent, instrument, side, quantity, entry price
    and declared stop, undispatched, its initial margin the base notional over the target
    leverage, rounded up to the cent."""
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price is not None
    assert approval.provenance is not None
    spec = inputs.instrument(approval.key)
    assert spec is not None
    base = Fraction(approval.quantity) * Fraction(spec.contract_value or 1)
    margin = math.ceil(base * Fraction(approval.entry_price) / approval.target_leverage * 100)
    return ReservationView(
        reservation_id=f"rsv-mv-rk-{index}",
        intent_id=approval.intent_id,
        book=approval.book,
        symbol=approval.symbol,
        venue=approval.venue,
        trade_ref=None,
        direction=PositionDirection.LONG,
        quantity=approval.quantity,
        entry_price=approval.entry_price,
        stop_price=approval.provenance.declared_stop,
        margin_asset=approval.margin_asset,
        margin=D(margin) / 100,
        valid_until_utc_ns=approval.valid_until_utc_ns,
        dispatched=False,
    )


def _mv_rk_charge(row: ReservationView, inputs: RiskInputs, policy: EvaluationPolicy) -> Fraction:
    """The per-trade fence charge of a reservation (risk_ceilings G6, as ``_fence_charge`` writes
    it) at the closing fee f_v of ITS venue: its base quantity's loss from entry to stop, both
    fills' fees and the stop's slippage allowance, rounded up to the money grid."""
    ceiling = policy.ceiling
    assert ceiling is not None
    spec = inputs.instrument(row.key)
    assert spec is not None
    fee = Fraction(ceiling.f_v[spec.venue_id])
    slip = Fraction(ceiling.slippage_allowance)
    entry, stop = Fraction(row.entry_price), Fraction(row.stop_price)
    base = Fraction(row.quantity) * Fraction(spec.contract_value or 1)
    loss = base * (abs(entry - stop) + fee * (entry + stop) + slip * stop)
    return math.ceil(loss / MONEY) * MONEY


def _mv_rk_budget(policy: EvaluationPolicy, venue: VenueId) -> Fraction:
    """``venue``'s per-trade fence budget for undispatched entries (``_fence_budget`` of that
    venue's own guard facts and steps)."""
    ceiling, guard = policy.ceiling, policy.guard
    assert ceiling is not None
    assert guard is not None
    facts = guard.venues[venue]
    cap = ceiling.values[CeilingKey.RISK_PER_TRADE]
    assert isinstance(cap, Decimal)
    share = min(Fraction(cap), Fraction(facts.steps.risk_per_trade))
    return share * Fraction(facts.equity_guard_usd) * (1 - Fraction(policy.fence_margin))


def test_rk_t06_twenty_entries_on_three_venues_never_jointly_breach_a_cap_of_either_layer() -> None:
    """RK-T06 on a book of three venues (MVP-1's variant, multi-venue plan task MV14): the 60
    entries, each APPROVED alone on the clean book under both layers, jointly ask far more than
    each venue's guard fence admits, more instruments than the count cap and one coin on two
    venues. Decided one at a time as the book's one admission lock takes them, each on the
    reservations of the decisions before it (as the collector serves the committed ledger), with
    the AGGREGATE scope at the registered defaults (one bet per coin): the oracle checks every
    approval, in Fraction from the raw rows alone, inside every AGGREGATE cap on E_agg and every
    cap of its own venue on E_v; the joint book holds at most the count cap of instruments, one
    venue per coin and, venue by venue, its own reservations within its fence; entries are
    approved on all three venues and refused, among others, for a coin another venue holds."""
    world = _mv_rk_world()
    scope = world.scope(mv_policy())
    order = _mv_rk_order()
    limits, policy = world.limits, world.policy
    assert len(order) == len(_MV_RK_VENUES) * len(COINS) == 60
    assert Counter(venue for venue, _ in order) == Counter(
        {item.venue: 20 for item in _MV_RK_VENUES}
    )
    alone = [
        decide(*world.entry(venue, coin, _MV_RK_REQUEST_BP), aggregate=scope)
        for venue, coin in order
    ]
    assert all(answer.verdict.decision in APPROVED for answer in alone)
    demand = sum(
        (
            _mv_rk_charge(_mv_rk_reservation(index, answer, world.inputs), world.inputs, policy)
            for index, answer in enumerate(alone)
        ),
        Fraction(0),
    )
    assert all(demand > 2 * _mv_rk_budget(policy, item.venue) for item in _MV_RK_VENUES)
    assert len(order) > limits.max_open_positions
    assert len({coin for _, coin in order}) < len(order)
    held = world.inputs
    whole = oracle_equity(held, world.venues)
    refused: Counter[RiskCode] = Counter()
    for index, (venue, coin) in enumerate(order):
        case = world.entry(venue, coin, _MV_RK_REQUEST_BP, inputs=held)
        answer = decide(*case, aggregate=scope)
        assert RiskCode.CALC_FAILURE not in _codes(answer)
        approval = answer.approval
        if approval is None:
            refused.update(_codes(answer))
            continue
        assert approval.entry_price is not None
        assert approval.provenance is not None
        unit = oracle_unit(
            held,
            approval.key,
            side=PositionDirection.LONG,
            entry=Fraction(approval.entry_price),
            stop=Fraction(approval.provenance.declared_stop),
            leverage=approval.target_leverage,
        ).times(Fraction(approval.quantity))
        rows = oracle_rows(held)
        assert oracle_excess(rows, unit, equity=whole, limits=limits) == ()
        own = [row for row in rows if row.venue is venue]
        equity = oracle_equity(held, {venue})
        assert oracle_excess(own, unit, equity=equity, limits=limits, venue=True) == ()
        reservation = _mv_rk_reservation(index, answer, held)
        held = held.model_copy(update={"reservations": (*held.reservations, reservation)})
    reserved = held.reservations
    assert 1 < len(reserved) <= limits.max_open_positions
    venues = [row.key.venue for row in reserved]
    assert set(venues) == set(world.venues)
    coins = [_coin_of_symbol(row.symbol) for row in reserved]
    assert len(set(coins)) == len(coins)
    for item in _MV_RK_VENUES:
        charged = sum(
            (_mv_rk_charge(row, held, policy) for row in reserved if row.key.venue is item.venue),
            Fraction(0),
        )
        assert charged <= _mv_rk_budget(policy, item.venue)
    assert refused[RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE] > 0


def _coin_of_symbol(symbol: str) -> str:
    """The coin of a listed symbol of these books (``CDUSDT`` and ``CD-USDT-SWAP``: ``CD``)."""
    return symbol.removesuffix("-USDT-SWAP").removesuffix("USDT")


@dataclass
class _ScopedSource:
    """A declared read-only provider of the three-venue world for every intent: the stored
    ledger's own reservations, the intent's own venue policy (its leverage bound and margin
    terms) and the provider's copy of the AGGREGATE scope. Each collection logs its start and its
    end around a yield, so gathered evaluations interleave unless one lock keeps them apart."""

    world: MvWorld
    repository: MemoryRiskRepository
    scope: AggregateContext
    log: list[str] = field(default_factory=list)
    calls: Counter[str] = field(default_factory=Counter)

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        self.calls[intent.intent_id] += 1
        self.log.append(f"start {intent.intent_id}")
        await asyncio.sleep(0)
        self.log.append(f"end {intent.intent_id}")
        snapshot = self.repository.read(intent.book)
        assert snapshot is not None
        venue = intent.instrument_key.venue
        coin = _coin_of_symbol(intent.symbol)
        _, inputs, limits, _, derived, policy = self.world.entry(venue, coin, _MV_RK_REQUEST_BP)
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=inputs.model_copy(
                update={"reservations": reservation_views(snapshot.ledger).views}
            ),
            limits=limits,
            policy=policy,
            derived=derived,
            stage_a=None,
            aggregate=self.scope,
        )


def test_rk_t06_twenty_gathered_entries_on_three_venues_are_decided_one_at_a_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same 60 entries gathered through RiskEngine.evaluate with the AGGREGATE scope: the
    book's ONE admission lock (never one per venue: an entry on one venue changes what the
    AGGREGATE layer allows on every other) takes them one at a time, each collection starting
    only after the decision before it, of whatever venue, committed; each entry is collected and
    committed exactly once and the audit chain holds all 60. The persisted answers include
    approvals on every venue and refusals, and their committed reservations jointly obey every
    AGGREGATE cap, each venue's caps and its guard fence by the Fraction oracle."""
    world = _mv_rk_world()
    tap = TapSpy()
    repository = MemoryRiskRepository(
        states=world.states,
        ledgers=(empty_ledger(RiskBook.PAPER),),
        clock_config=_clock_config(),
        audit_tap=tap,
    )
    source = _ScopedSource(world, repository, world.scope(mv_policy()))
    engine = RiskEngine(
        repository,
        source,
        reservation_ids=CountingReservationIds(),
        journal=MemoryEmergencyJournal(),
        release_sha256=RELEASE,
    )
    commit = repository.commit

    def spy(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        source.log.append(f"commit {unit.request.intent.intent_id}")
        return commit(unit)

    monkeypatch.setattr(repository, "commit", spy)
    intents = [world.entry(venue, coin, _MV_RK_REQUEST_BP)[0] for venue, coin in _mv_rk_order()]
    assert len(intents) == 60
    assert Counter(intent.instrument_key.venue for intent in intents) == Counter(
        {item.venue: 20 for item in _MV_RK_VENUES}
    )

    async def run() -> list[GateAnswer]:
        return await asyncio.gather(*(engine.evaluate(intent) for intent in intents))

    answers = asyncio.run(run())
    once = Counter({intent.intent_id: 1 for intent in intents})
    assert source.calls == once
    steps = [source.log[index : index + 3] for index in range(0, len(source.log), 3)]
    assert len(steps) == len(intents)
    for step in steps:
        name = step[0].removeprefix("start ")
        assert step == [f"start {name}", f"end {name}", f"commit {name}"]
    assert Counter(step[0].removeprefix("start ") for step in steps) == once
    for intent, answer in zip(intents, answers, strict=True):
        assert RiskCode.CALC_FAILURE not in _codes(answer)
        assert RiskCode.AUDIT_WRITE_FAILED not in _codes(answer)
        assert _committed(repository, intent) == answer
    decisions = Counter(answer.verdict.decision for answer in answers)
    assert decisions[VerdictDecision.REJECTED] > 0
    assert sum(decisions[decision] for decision in APPROVED) > 1
    verify_chain(tap.records, start=GENESIS_HASH)
    assert len(tap.records) == len(intents)
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.stamp.audit_head == tap.records[-1].record_hash
    reserved = reservation_views(snapshot.ledger).views
    approvals = {
        answer.approval.reservation_id: answer.approval
        for answer in answers
        if answer.approval is not None
    }
    assert {row.reservation_id: row.quantity for row in reserved} == {
        name: approval.quantity for name, approval in approvals.items()
    }
    assert all(not row.dispatched for row in reserved)
    assert {row.key.venue for row in reserved} == set(world.venues)
    coins = [_coin_of_symbol(row.symbol) for row in reserved]
    assert len(set(coins)) == len(coins)
    for row in reserved:
        inputs = world.inputs.model_copy(
            update={"reservations": tuple(item for item in reserved if item is not row)}
        )
        approval = approvals[row.reservation_id]
        unit = oracle_unit(
            inputs,
            row.key,
            side=row.direction,
            entry=Fraction(row.entry_price),
            stop=Fraction(row.stop_price),
            leverage=approval.target_leverage,
        ).times(Fraction(row.quantity))
        rows = oracle_rows(inputs)
        assert (
            oracle_excess(
                rows, unit, equity=oracle_equity(inputs, world.venues), limits=world.limits
            )
            == ()
        )
        own = [item for item in rows if item.venue is row.key.venue]
        assert (
            oracle_excess(
                own,
                unit,
                equity=oracle_equity(inputs, {row.key.venue}),
                limits=world.limits,
                venue=True,
            )
            == ()
        )
    for venue in world.venues:
        charged = sum(
            (
                _mv_rk_charge(row, world.inputs, world.policy)
                for row in reserved
                if row.key.venue is venue
            ),
            Fraction(0),
        )
        assert charged <= _mv_rk_budget(world.policy, venue)


# --- dry_run against evaluate (P4:1147) ------------------------------------------------------


def test_dry_run_equals_evaluate_on_the_same_snapshot_and_leaves_no_trace() -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    root = rig.repository._capture_root()
    preview = asyncio.run(rig.engine.dry_run(intent))
    assert rig.repository._capture_root() is root
    assert rig.ids.calls == []
    assert rig.journal.failures == ()
    assert rig.tap.records == []
    assert rig.engine.audit_failures == 0
    assert rig.repository.lookup(EvaluationRequest(intent)) is None
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert answer.verdict.decision in APPROVED
    assert answer.approval is not None
    excepted = {"dry_run", "reservation_id", "policy_hash"}
    assert preview.verdict.model_dump(exclude=excepted) == answer.verdict.model_dump(
        exclude=excepted
    )
    assert preview.verdict.dry_run
    assert preview.verdict.reservation_id is None
    assert preview.approval is None
    assert not answer.verdict.dry_run
    (named,) = rig.ids.calls
    assert named[0] == intent.intent_id
    reservation = DerivedReservationIds().next_id(intent, named[1])
    assert answer.verdict.reservation_id == answer.approval.reservation_id == reservation
    # The policy hashes differ by the reservation alone: the preview cites the kernel's
    # internal candidate policy (not a dry run, no reservation), the decision names its own.
    policy = rig.world.policy_of(intent)
    assert preview.verdict.policy_hash == replace(policy, dry_run=False).policy_hash
    assert answer.verdict.policy_hash == (
        replace(policy, dry_run=False, reservation_id=reservation).policy_hash
    )
    assert rig.repository._capture_root() is not root


# --- duplicate id and stale intent (P4:1148) -------------------------------------------------


def test_a_repeated_request_answers_its_original_and_another_under_its_id_is_refused() -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    first = asyncio.run(rig.engine.evaluate(intent))
    assert first.approval is not None
    root, calls = rig.repository._capture_root(), Counter(rig.source.calls)
    again = asyncio.run(rig.engine.evaluate(intent))
    assert again == first
    other = TradeIntent.model_validate(
        {**plain_object(intent), "sizing": {"basis": "NOTIONAL_FRACTION", "value": "0.01"}}
    )
    assert other.intent_id == intent.intent_id
    assert content_hash(other) != content_hash(intent)
    refused = asyncio.run(rig.engine.evaluate(other))
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert _codes(refused) == (RiskCode.DUPLICATE_INTENT, RiskCode.CALC_FAILURE)
    assert refused.approval is None
    assert not refused.verdict.dry_run
    assert rig.repository._capture_root() is root
    assert rig.source.calls == calls
    assert _committed(rig.repository, intent) == first
    assert len(rig.tap.records) == 1


def test_a_concurrent_request_under_the_same_id_is_refused_and_commits_nothing() -> None:
    """Both lookups precede any commit; the second holder of the lock meets the first's receipt
    at its commit and answers DUPLICATE_INTENT."""
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    other = TradeIntent.model_validate(
        {**plain_object(intent), "sizing": {"basis": "NOTIONAL_FRACTION", "value": "0.01"}}
    )

    async def run() -> tuple[GateAnswer, GateAnswer]:
        return await asyncio.gather(rig.engine.evaluate(intent), rig.engine.evaluate(other))

    first, second = asyncio.run(run())
    assert first.approval is not None
    assert _codes(second) == (RiskCode.DUPLICATE_INTENT, RiskCode.CALC_FAILURE)
    assert second.approval is None
    assert rig.source.calls[intent.intent_id] == 2
    assert len(rig.tap.records) == 1
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert len(snapshot.ledger.items) == 1
    assert _committed(rig.repository, intent) == first


@pytest.mark.parametrize("age", ["at-ttl", "past-ttl"])
def test_a_stale_intent_is_refused_and_audited_with_its_citations(age: str) -> None:
    world = _simulation_world(1)
    ttl = world.policy.intent_ttl_ns
    created = NOW_UTC_NS - ttl - (1 if age == "past-ttl" else 0)
    intent = TradeIntent.model_validate(
        {**plain_object(world.intents[0]), "created_utc_ns": created}
    )
    rig = _rig(replace(world, intents=(intent,)))
    answer = asyncio.run(rig.engine.evaluate(intent))
    if age == "at-ttl":
        assert answer.verdict.decision in APPROVED
        return
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.STALE_INTENT in _codes(answer)
    assert answer.approval is None
    assert _committed(rig.repository, intent) == answer
    (record,) = rig.tap.records
    assert _same_record(record, answer)
    assert type(record) is RiskCheckRecord
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert snapshot.stamp.audit_head == record.record_hash
    assert not snapshot.ledger.items
    ceiling, guard = world.policy.ceiling, world.policy.guard
    assert ceiling is not None
    assert guard is not None
    assert record.ceiling_set_sha256 == ceiling.sha256
    assert record.guard_facts_sha256 == sha256(wire_encode(guard)).hexdigest()
    assert record.facts_seq == guard.facts_seq
    assert record.decision_context_sha256 is not None
    assert rig.repository.load_context(record.record_hash) is not None


# --- audit order and both audit-failure rules (P4:1149, INV-20) ------------------------------


def _refuse_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    """The independent verifier refuses every approval."""
    monkeypatch.setattr(engine_module, "verify_approval", lambda *_args: False)


@pytest.mark.parametrize("kind", ["approval", "no-release", "verify-refused", "reduction"])
def test_the_check_record_reaches_the_tap_before_evaluate_returns(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every path writes its record before the answer: an approval and a reduction (each a
    unit of its own), a fault and a verifier's refusal (a payload-free record). Checked from
    inside the event loop, right after the await, so a write scheduled for later fails."""
    world = _close_world() if kind == "reduction" else _simulation_world(1)
    intent = world.intents[0]
    seen: list[tuple[str, str]] = []
    holder: list[MemoryRiskRepository] = []

    def probe(record: ChainedRecord) -> None:
        # Inside the publication section: the root has not been swapped yet.
        seen.append((record.record_hash, holder[0]._root.head))

    rig = _rig(world, tap=TapSpy(probe=probe), release=None if kind == "no-release" else RELEASE)
    if kind == "verify-refused":
        _refuse_verification(monkeypatch)
    holder.append(rig.repository)
    before = rig.repository._capture_root().head

    async def run() -> tuple[GateAnswer, tuple[ChainedRecord, ...], str]:
        answer = await rig.engine.evaluate(intent)
        at_return = tuple(rig.tap.records)
        snapshot = rig.repository.read(intent.book)
        assert snapshot is not None
        return answer, at_return, snapshot.stamp.audit_head

    answer, at_return, head = asyncio.run(run())
    if kind == "approval":
        assert answer.approval is not None
    elif kind == "reduction":
        assert answer.verdict.decision is VerdictDecision.APPROVED
        assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    else:
        assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert len(at_return) == 1  # written before evaluate returned
    record = at_return[0]
    assert _same_record(record, answer)
    assert record.prev_hash == before
    assert seen == [(record.record_hash, before)]
    assert head == record.record_hash
    receipt = rig.repository.lookup(EvaluationRequest(intent))
    assert receipt is not None
    assert receipt.records[-1].to_json() == record.to_json()
    assert rig.engine.audit_failures == 0


def test_an_increase_whose_record_cannot_be_written_is_refused_with_no_reservation() -> None:
    probed: list[ChainedRecord] = []
    rig = _rig(_simulation_world(1), tap=TapSpy(failing=True, probe=probed.append))
    intent = rig.world.intents[0]
    root = rig.repository._capture_root()
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.AUDIT_WRITE_FAILED,)
    assert answer.approval is None
    assert answer.protection_approval is None
    assert answer.verdict.reservation_id is None
    assert answer.verdict.approved_quantity is None
    assert len(probed) == 1
    assert rig.tap.records == []
    assert rig.repository._capture_root() is root
    assert rig.repository.lookup(EvaluationRequest(intent)) is None
    assert rig.engine.audit_failures == 1
    assert rig.journal.failures == ()
    # Positive control: the same request is approved once the tap writes.
    rig.tap.failing = False
    assert asyncio.run(rig.engine.evaluate(intent)).approval is not None


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "MOVE_PROTECTION"])
def test_a_reduction_whose_record_cannot_be_written_is_returned_journaled_and_counted(
    action: str,
) -> None:
    world = _close_world(action=action)
    close = world.intents[0]
    expected = evaluate(close, world.inputs, None, None, None, None)
    assert expected.verdict.decision is VerdictDecision.APPROVED
    assert expected.verdict.effect is IntentEffect.RISK_REDUCING
    rig = _rig(world, tap=TapSpy(failing=True))
    root = rig.repository._capture_root()
    answer = asyncio.run(rig.engine.evaluate(close))
    assert answer == expected
    assert rig.repository._capture_root() is root
    assert rig.repository.lookup(EvaluationRequest(close)) is None
    assert rig.engine.audit_failures == 1
    (failure,) = rig.journal.failures
    assert type(failure) is AuditFailure
    assert content_hash(failure.intent) == content_hash(close)
    assert failure.answer == answer
    assert failure.record is not None
    assert _same_record(failure.record, answer)
    assert failure.record.prev_hash == root.head
    assert failure.error.startswith("AuditWriteError")


@pytest.mark.parametrize("kind", ["no-release", "verify-refused"])
def test_a_payload_free_refusal_whose_record_cannot_be_written_is_refused_and_counted(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-20 on the payload-free path: the refusal keeps its codes, adds
    SYS.AUDIT_WRITE_FAILED and is counted; nothing is committed or journaled."""
    rig = _rig(
        _simulation_world(1),
        tap=TapSpy(failing=True),
        release=None if kind == "no-release" else RELEASE,
    )
    if kind == "verify-refused":
        _refuse_verification(monkeypatch)
    intent = rig.world.intents[0]
    root = rig.repository._capture_root()
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.CALC_FAILURE, RiskCode.AUDIT_WRITE_FAILED)
    assert answer.approval is None
    assert rig.engine.audit_failures == 1
    assert rig.repository._capture_root() is root
    assert rig.repository.lookup(EvaluationRequest(intent)) is None
    assert rig.journal.failures == ()


def test_a_reduction_that_loses_every_publication_race_is_returned_journaled_and_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-20 and D9: a reduction is never refused, not even when the book moves under every
    one of its bounded attempts."""
    world = _close_world()
    close = world.intents[0]
    rig = _rig(world)
    attempts: list[PreparedDecision] = []

    def racing(unit: PreparedDecision) -> Stale:
        attempts.append(unit)
        return Stale(unit.expected)

    monkeypatch.setattr(rig.repository, "commit", racing)
    answer = asyncio.run(rig.engine.evaluate(close))
    assert answer == evaluate(close, world.inputs, None, None, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert len(attempts) == engine_module._ATTEMPTS
    assert rig.source.calls[close.intent_id] == engine_module._ATTEMPTS
    assert rig.engine.audit_failures == 1
    (failure,) = rig.journal.failures
    assert failure.error == "the publication lost every bounded race"
    assert failure.answer == answer
    assert failure.record is not None
    assert _same_record(failure.record, answer)
    assert rig.repository.lookup(EvaluationRequest(close)) is None
    assert rig.ids.calls == []


def test_a_failing_journal_never_refuses_the_reduction() -> None:
    class Broken:
        def append(self, failure: AuditFailure) -> None:
            raise OSError(f"journal down for {failure.intent.intent_id}")

    world = _close_world()
    rig = _rig(world, tap=TapSpy(failing=True), journal=Broken())
    answer = asyncio.run(rig.engine.evaluate(world.intents[0]))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert rig.engine.audit_failures == 1


# --- UNRESTORED on a durable fake (P4:1151) ----------------------------------------------------


def test_a_durable_unrestored_live_state_refuses_increases_and_admits_reductions() -> None:
    world = _close_world(RiskBook.LIVE, durable=True)
    assert world.state.durable
    assert world.state.status is StateStatus.UNRESTORED
    rig = _rig(world)
    assert rig.repository.is_durable() is False
    close, entry = world.intents
    increase = asyncio.run(rig.engine.evaluate(entry))
    assert increase.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.STATE_NOT_RESTORED in _codes(increase)
    assert increase.approval is None
    assert _committed(rig.repository, entry) == increase
    reduction = asyncio.run(rig.engine.evaluate(close))
    assert reduction.verdict.decision is VerdictDecision.APPROVED
    assert reduction.verdict.effect is IntentEffect.RISK_REDUCING
    assert _committed(rig.repository, close) == reduction
    assert [
        _same_record(record, answer)
        for record, answer in zip(rig.tap.records, (increase, reduction), strict=True)
    ] == [True, True]


# --- INV-20 with the production collector --------------------------------------------------


@dataclass
class StalledDepth:
    """DepthSource whose every read waits for ``release``; it counts the reads."""

    release: asyncio.Event
    entered: asyncio.Event
    calls: int = 0

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        self.calls += 1
        self.entered.set()
        await self.release.wait()
        del key
        return None


@dataclass
class RaisingGuard:
    """VirtualGuardSource whose every read raises GuardUnavailable; it counts the reads."""

    reads: int = 0

    def ceilings(self) -> CeilingView:
        self.reads += 1
        raise GuardUnavailable("the guard double raises")

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        del canary, canary_other_venues
        self.reads += 1
        raise GuardUnavailable("the guard double raises")


def _terms(policy: EvaluationPolicy) -> PolicyTerms:
    return PolicyTerms(
        method=policy.method,
        book_terms=policy.book_terms,
        intent_ttl_ns=policy.intent_ttl_ns,
        verdict_max_age_ns=policy.verdict_max_age_ns,
        max_guard_age_ns=policy.max_guard_age_ns,
        authority_margin_ns=policy.authority_margin_ns,
        stop_slippage_bps=policy.stop_slippage_bps,
        entry_slippage_bps=policy.entry_slippage_bps,
        funding_intervals=policy.funding_intervals,
        live_stage=policy.live_stage,
        downward_multipliers=policy.downward_multipliers,
        fence_margin=policy.fence_margin,
        fast=policy.fast,
        engine_version=policy.engine_version,
        gate_policy=policy.gate_policy,
        venue_terms=policy.venue_terms,
    )


def test_a_reduction_completes_while_an_entry_stalls_under_the_lock_and_the_guard_raises() -> None:
    """The production RiskCollector: an entry holds the book lock while its depth read stalls;
    a CLOSE of the held position is decided and committed meanwhile. Released, the entry meets
    the raising guard and is refused (the stall and the guard failure were real)."""
    world = _close_world()
    close, entry = world.intents
    guard = RaisingGuard()
    repository = MemoryRiskRepository(
        states=(world.state,),
        ledgers=(empty_ledger(world.state.book),),
        clock_config=_clock_config(),
    )

    async def run() -> tuple[GateAnswer, GateAnswer, StalledDepth, bool]:
        depth = StalledDepth(asyncio.Event(), asyncio.Event())
        sources = replace(venue_sources_of(world.inputs, VenueId.BINANCE), depth=depth)
        collector = RiskCollector(
            repository,
            venues={VenueId.BINANCE: sources},
            operating=FakeOperatingReader(world.inputs.operating, world.inputs.global_quality),
            clock=FixedClock((NOW_UTC_NS,)),
            terms=_terms(world.policy),
            offline_limits=world.limits,
            guards=GuardSources(virtual={world.state.book: guard}),
        )
        engine = RiskEngine(repository, collector, release_sha256=RELEASE)
        pending = asyncio.create_task(engine.evaluate(entry))
        await asyncio.wait_for(depth.entered.wait(), timeout=10)
        reduced = await asyncio.wait_for(engine.evaluate(close), timeout=10)
        stalled = not pending.done() and depth.calls == 1 and guard.reads == 0
        depth.release.set()
        refused = await asyncio.wait_for(pending, timeout=60)
        return reduced, refused, depth, stalled

    reduced, refused, depth, stalled = asyncio.run(run())
    assert stalled
    assert reduced.verdict.decision is VerdictDecision.APPROVED
    assert reduced.verdict.effect is IntentEffect.RISK_REDUCING
    assert _committed(repository, close) == reduced
    assert refused.verdict.decision is VerdictDecision.REJECTED
    assert refused.approval is None
    assert guard.reads > 0
    assert depth.calls >= 1
    assert _committed(repository, entry) == refused


# --- the steps of an increase ---------------------------------------------------------------


@pytest.mark.parametrize("owned", [True, False], ids=["owned-time", "no-owned-time"])
def test_a_due_reservation_is_tombstoned_at_the_owned_time_before_the_stamp(owned: bool) -> None:
    """The held reservation is due at the packet's moment. With an owned exchange-corrected
    time it is tombstoned at THAT time before the stamp, so one collection decides without it.
    Without one nothing expires (the provider's moment never drives the write): it stays
    counted and L0 refuses the entry."""
    case, ledger = _hold_case(expired=True)
    rig = _rig(_world(case), ledger=ledger, owned_ms=OWNED_MS if owned else None)
    intent = case[0]
    held = ledger.items[0].spec.original
    assert held.valid_until_utc_ns < case[1].now_utc_ns
    now = RepositoryClock(rig.repository).now_utc_ns()
    preview = asyncio.run(rig.engine.dry_run(intent))
    assert preview.verdict.decision in APPROVED
    before = rig.repository.read(RiskBook.PAPER)
    assert before is not None
    assert before.ledger.items[0].expired_at_ns is None
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert rig.source.calls[intent.intent_id] == 2  # the preview, then one collection
    assert _committed(rig.repository, intent) == answer
    snapshot = rig.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    items = {item.spec.original.reservation_id: item for item in snapshot.ledger.items}
    if not owned:
        assert now is None
        assert items[held.reservation_id].expired_at_ns is None
        assert answer.approval is None
        assert answer.verdict.gates is not None
        assert not any("EVALUATE_FAULT" in note for note in answer.verdict.gates.notes)
        return
    assert now is not None
    assert now != case[1].now_utc_ns
    assert answer.approval is not None
    assert items[held.reservation_id].expired_at_ns == now
    record = rig.tap.records[-1]
    assert type(record) is RiskCheckRecord
    anchor = rig.repository.load_context(record.record_hash)
    assert anchor is not None
    context = DecisionContextV2.from_bytes(
        anchor.context_bytes, expected_context_hash=anchor.context_hash
    )
    assert context.payload.decision.inputs.reservations == ()


def test_a_protection_widening_commits_its_context_and_names_no_reservation() -> None:
    case = management_case()
    rig = _rig(_world(case))
    answer = asyncio.run(rig.engine.evaluate(case[0]))
    assert answer.protection_approval is not None
    assert answer.approval is None
    assert answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert rig.ids.calls == []
    (record,) = rig.tap.records
    assert type(record) is RiskCheckRecord
    assert record.decision_context_sha256 is not None
    snapshot = rig.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert not snapshot.ledger.items
    assert _committed(rig.repository, case[0]) == answer


def test_without_a_release_an_executable_answer_is_refused_and_recorded() -> None:
    rig = _rig(_simulation_world(1), release=None)
    intent = rig.world.intents[0]
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/record: fault identity hash, not source evidence",
    )
    assert _committed(rig.repository, intent) == answer
    (record,) = rig.tap.records
    assert _cites(record, rig.world.policy)
    assert record.at_utc_ns == rig.world.inputs.now_utc_ns
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert not snapshot.ledger.items


def test_an_approval_the_independent_verifier_refuses_is_rejected_and_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    seen: list[GateAnswer] = []

    def refuse(*args: Any) -> bool:
        seen.append(args[-1])
        return False

    monkeypatch.setattr(engine_module, "verify_approval", refuse)
    answer = asyncio.run(rig.engine.evaluate(intent))
    (candidate,) = seen
    assert candidate.approval is not None
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None
    assert answer.verdict.approved_quantity is None
    assert answer.verdict.inputs_hash == candidate.verdict.inputs_hash
    assert _committed(rig.repository, intent) == answer
    (record,) = rig.tap.records
    assert _cites(record, rig.world.policy)
    assert record.at_utc_ns == rig.world.inputs.now_utc_ns
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert not snapshot.ledger.items


def test_a_cash_refusal_is_committed_as_an_audited_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    commit = rig.repository.commit

    def short(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        if unit.reservation_spec is None:
            return commit(unit)
        return CashBudgetRejected(
            unit.request,
            unit.expected,
            RiskCode.INSUFFICIENT_MARGIN,
            "fixture: the pool is short",
            None,
            None,
            None,
            None,
            unit.records[-1].record_hash,
        )

    monkeypatch.setattr(rig.repository, "commit", short)
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.INSUFFICIENT_MARGIN,)
    assert answer.approval is None
    assert _committed(rig.repository, intent) == answer
    (record,) = rig.tap.records
    assert _cites(record, rig.world.policy)
    assert record.at_utc_ns == rig.world.inputs.now_utc_ns
    snapshot = rig.repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    assert not snapshot.ledger.items


@pytest.mark.parametrize("lost", [1, 4])
def test_a_lost_publication_race_is_decided_again_within_its_bound(
    monkeypatch: pytest.MonkeyPatch, lost: int
) -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    commit = rig.repository.commit
    attempts: list[PreparedDecision] = []

    def racing(unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        attempts.append(unit)
        if unit.reservation_spec is not None and len(attempts) <= lost:
            return Stale(unit.expected)
        return commit(unit)

    monkeypatch.setattr(rig.repository, "commit", racing)
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert rig.source.calls[intent.intent_id] == lost + (1 if lost < 4 else 0)
    if lost < 4:
        assert answer.approval is not None
        assert len(attempts) == lost + 1
        return
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/publication-attempts: fault identity hash, not source evidence",
    )
    assert _committed(rig.repository, intent) == answer
    # The exhausted decision is recorded with the facts its latest unit was judged on.
    (record,) = rig.tap.records
    assert _cites(record, rig.world.policy)
    assert record.at_utc_ns == rig.world.inputs.now_utc_ns
    assert rig.engine.audit_failures == 0


@pytest.mark.parametrize("moved", [True, False], ids=["view-moved", "view-kept"])
def test_a_collection_failure_is_collected_again_only_when_the_view_moved(moved: bool) -> None:
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]

    def fail() -> None:
        if moved:
            rig.repository.clock_source().invalidate()  # a new root; the book itself is unchanged

    rig.source.fail_once = fail
    answer = asyncio.run(rig.engine.evaluate(intent))
    if moved:
        assert answer.approval is not None
        assert rig.source.calls[intent.intent_id] == 2
        return
    assert rig.source.calls[intent.intent_id] == 1
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/collection: fault identity hash, not source evidence",
    )
    assert "private-marker" not in answer.model_dump_json()
    assert _committed(rig.repository, intent) == answer


@pytest.mark.parametrize("mover", ["reduction", "publication"])
def test_a_root_replaced_during_a_successful_collection_is_collected_again(
    mover: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The entry's first collection succeeds while the root is replaced under it: by a
    lock-free reduction of the same book (the book's stamp moves), or by a clock publication
    (the stamp stays). Either way the entry is collected again under the same lock and decided
    on the current root: a genuine verdict, never a fault."""
    world = _close_world() if mover == "reduction" else _simulation_world(1)
    intent = world.intents[-1]
    rig = _rig(world)
    before = rig.repository.read(intent.book)
    assert before is not None
    original = rig.source.collect
    reduced: list[GateAnswer] = []
    moved: list[str] = []

    async def collect(request: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        if request.intent_id == intent.intent_id and not moved:
            moved.append(mover)
            if mover == "reduction":
                reduced.append(await rig.engine.evaluate(world.intents[0]))
            else:
                rig.repository.clock_source().invalidate()
        return await original(request, expected)

    monkeypatch.setattr(rig.source, "collect", collect)
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert moved == [mover]
    assert rig.source.calls[intent.intent_id] == 2
    assert RiskCode.CALC_FAILURE not in _codes(answer)
    assert _committed(rig.repository, intent) == answer
    after = rig.repository.read(intent.book)
    assert after is not None
    if mover == "reduction":
        (close,) = reduced
        assert close.verdict.effect is IntentEffect.RISK_REDUCING
        assert _committed(rig.repository, world.intents[0]) == close
        assert after.stamp.revision == before.stamp.revision + 2
        return
    assert answer.approval is not None
    assert len(rig.ids.calls) == 1  # named once, on the current root only
    assert after.stamp.revision == before.stamp.revision + 1


def test_a_publication_during_every_collection_exhausts_the_bound_and_refuses_it() -> None:
    """The documented liveness bound of _ATTEMPTS: a publisher faster than one collection
    starves an increase, which is then refused (recorded, never approved, not an audit
    failure), and no reservation is named."""
    rig = _rig(_simulation_world(1))
    intent = rig.world.intents[0]
    clock = rig.repository.clock_source()

    def publish() -> None:
        clock.invalidate()

    rig.source.during = [publish] * engine_module._ATTEMPTS
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert rig.source.during == []
    assert rig.source.calls[intent.intent_id] == engine_module._ATTEMPTS
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/publication-attempts: fault identity hash, not source evidence",
    )
    assert _committed(rig.repository, intent) == answer
    assert rig.ids.calls == []
    assert rig.engine.audit_failures == 0


def test_a_fault_before_the_decision_policy_is_bound_still_cites_the_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _simulation_world(1)
    rig = _rig(world)
    intent = world.intents[0]

    def broken(*_args: object) -> DerivedInputs:
        raise ValueError("fixture: the derived graph cannot be bound")

    monkeypatch.setattr(engine_module, "_derived", broken)
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/evaluation: fault identity hash, not source evidence",
    )
    assert _committed(rig.repository, intent) == answer
    (record,) = rig.tap.records
    assert _cites(record, world.policy)
    assert record.at_utc_ns == world.inputs.now_utc_ns
    assert rig.ids.calls == []


@pytest.mark.parametrize("failure", ["none", "every-race-lost", "tap-failing"])
def test_a_reduction_seen_only_under_the_lock_is_published_as_a_reduction(
    failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A MOVE_PROTECTION first collected against a tighter held stop (so a widening, an
    increase) and then, under the lock, against the held stop it tightens: it is decided and
    published as a reduction, names no reservation, and is never refused (INV-20, D9): a lost
    race or an unwritable record returns it, journaled and counted."""
    world = _close_world(action="MOVE_PROTECTION")
    move = world.intents[0]
    account = world.inputs.accounts[0]
    (held,) = account.positions
    tighter = held.model_copy(update={"stop_price": D(82000)})
    widened = world.inputs.model_copy(
        update={"accounts": (account.model_copy(update={"positions": (tighter,)}),)}
    )
    assert classify_effect(move, widened) is IntentEffect.RISK_INCREASING
    assert classify_effect(move, world.inputs) is IntentEffect.RISK_REDUCING
    rig = _rig(world, tap=TapSpy(failing=failure == "tap-failing"))
    rig.source.queued = [widened]
    attempts: list[PreparedDecision] = []
    if failure == "every-race-lost":

        def racing(unit: PreparedDecision) -> Stale:
            attempts.append(unit)
            return Stale(unit.expected)

        monkeypatch.setattr(rig.repository, "commit", racing)
    answer = asyncio.run(rig.engine.evaluate(move))
    assert answer == evaluate(move, world.inputs, None, None, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert rig.ids.calls == []
    if failure == "none":
        assert rig.source.calls[move.intent_id] == 2
        assert _committed(rig.repository, move) == answer
        assert rig.engine.audit_failures == 0
        return
    assert rig.repository.lookup(EvaluationRequest(move)) is None
    assert rig.engine.audit_failures == 1
    (journaled,) = rig.journal.failures
    assert journaled.answer == answer
    if failure == "tap-failing":
        assert rig.source.calls[move.intent_id] == 2
        assert journaled.error.startswith("AuditWriteError")
        return
    assert rig.source.calls[move.intent_id] == 1 + engine_module._ATTEMPTS
    assert len(attempts) == engine_module._ATTEMPTS
    assert journaled.error == "the publication lost every bounded race"


def test_a_store_refusal_that_is_not_an_audit_failure_refuses_the_increase_uncounted() -> None:
    """A pending virtual book: the store refuses every increase until its genesis
    (VirtualGenesisUnavailable), the decision and its fault record alike. The entry is
    REJECTED CALC_FAILURE with nothing written, and no audit failure is counted or journaled:
    the audit sink is healthy."""
    world = _simulation_world(1)
    tap = TapSpy()
    pending = VirtualAccountConfig(
        book=RiskBook.SIMULATION,
        starting_equity_usd=D(10_000),
        origin=VirtualSeedOrigin(
            key="paper.starting_equity_usd",
            version=0,
            source="REGISTRY_DEFAULT",
            row_timestamp_utc_ns=None,
            actor_kind=None,
        ),
    )
    repository = MemoryRiskRepository(
        states=(),
        ledgers=(empty_ledger(RiskBook.SIMULATION),),
        clock_config=_clock_config(),
        pending_virtual=(pending,),
        audit_tap=tap,
    )
    journal = MemoryEmergencyJournal()
    engine = RiskEngine(
        repository, Source(world, repository), journal=journal, release_sha256=RELEASE
    )
    intent = world.intents[0]
    answer = asyncio.run(engine.evaluate(intent))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/publication: fault identity hash, not source evidence",
    )
    assert engine.audit_failures == 0
    assert journal.failures == ()
    assert tap.records == []
    assert repository.lookup(EvaluationRequest(intent)) is None


def test_an_unconfigured_book_refuses_the_increase_uncounted() -> None:
    rig = _rig(_simulation_world(1))
    intent = TradeIntent.model_validate(
        {**plain_object(rig.world.intents[0]), "book": RiskBook.PAPER.value}
    )
    answer = asyncio.run(rig.engine.evaluate(intent))
    assert _codes(answer) == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.gates is not None
    assert answer.verdict.gates.notes == (
        "EVALUATE_FAULT/book: fault identity hash, not source evidence",
    )
    assert rig.engine.audit_failures == 0
    assert rig.tap.records == []
    assert rig.source.calls == Counter()


# --- the ports ------------------------------------------------------------------------------


def test_the_doubles_and_the_default_ports_serve_their_protocols() -> None:
    ids: ReservationIds = CountingReservationIds()
    journal: EmergencyJournalSink = MemoryEmergencyJournal()
    tap: AuditSink = TapSpy()
    assert isinstance(ids, ReservationIds)
    assert isinstance(DerivedReservationIds(), ReservationIds)
    assert isinstance(journal, EmergencyJournalSink)
    assert isinstance(tap, AuditSink)
    assert tap.head_hash() == GENESIS_HASH
    assert "Phase 4 memory sink; the durable store is Phase 5" in (
        MemoryEmergencyJournal.__doc__ or ""
    )
    with pytest.raises(TypeError, match="exact AuditFailure"):
        MemoryEmergencyJournal().append(object())  # type: ignore[arg-type]


def test_derived_reservation_ids_are_a_function_of_book_intent_and_stamp() -> None:
    world = _simulation_world(2)
    first, second = world.intents
    stamp = AdmissionStamp(RiskBook.SIMULATION, 3, "a" * 64)
    named = DerivedReservationIds().next_id(first, stamp)
    assert named == DerivedReservationIds().next_id(first, stamp)
    assert named.startswith("rsv_")
    assert len(named) == 44
    assert named != DerivedReservationIds().next_id(second, stamp)
    assert named != DerivedReservationIds().next_id(first, replace(stamp, revision=4))
    assert named != DerivedReservationIds().next_id(first, replace(stamp, audit_head="b" * 64))
    with pytest.raises(ValueError, match="another book"):
        DerivedReservationIds().next_id(first, replace(stamp, book=RiskBook.PAPER))


@pytest.mark.parametrize(
    "change",
    [
        {"release_sha256": "not-a-hash"},
        {"engine_version": "bad version"},
        {"journal": object()},
        {"reservation_ids": object()},
    ],
)
def test_the_engine_refuses_malformed_injected_terms(change: dict[str, Any]) -> None:
    world = _simulation_world(1)
    repository = MemoryRiskRepository(
        states=(world.state,),
        ledgers=(empty_ledger(world.state.book),),
        clock_config=_clock_config(),
    )
    with pytest.raises((TypeError, ValueError)):
        RiskEngine(repository, Source(world, repository), **change)


def test_evaluate_refuses_a_request_that_is_not_an_exact_trade_intent() -> None:
    rig = _rig(_simulation_world(1))
    with pytest.raises(TypeError, match="schema-valid TradeIntent"):
        asyncio.run(rig.engine.evaluate(plain_object(rig.world.intents[0])))  # type: ignore[arg-type]


# --- the repository's audit tap seam ---------------------------------------------------------


def _tapped_repository(case: FamilyCase, tap: AuditSink) -> MemoryRiskRepository:
    bybit = RiskState.start(
        book=case[0].book,
        scope=RiskScope.of_venue(VenueId.BYBIT),
        equity=D(1234),
        durable=False,
        now_ns=case[1].now_utc_ns,
    )
    return MemoryRiskRepository(
        states=(case[3], bybit),
        ledgers=(empty_ledger(case[0].book),),
        clock_config=_clock_config(),
        audit_tap=tap,
    )


def _two_record_unit(repository: MemoryRiskRepository, case: FamilyCase) -> PreparedDecision:
    snapshot = repository.read(case[0].book)
    assert snapshot is not None
    bybit = next(state for state in snapshot.states if state.scope.venue is VenueId.BYBIT)
    return _unit(repository, case, (bybit.model_copy(update={"consecutive_losses": 1}),))


def test_the_tap_sees_every_record_of_a_unit_in_order_before_the_swap() -> None:
    case = _case()
    heads: list[str] = []
    holder: list[MemoryRiskRepository] = []
    tap = TapSpy(probe=lambda _record: heads.append(holder[0]._root.head))
    repository = _tapped_repository(case, tap)
    holder.append(repository)
    unit = _two_record_unit(repository, case)
    before = repository._capture_root().head
    result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert [type(record) for record in tap.records] == [RiskStateRecord, RiskCheckRecord]
    assert [record.to_json() for record in tap.records] == [
        record.to_json() for record in unit.records
    ]
    assert heads == [before, before]
    assert repository._capture_root().head == unit.records[-1].record_hash
    # The tap holds its own copies: changing them changes nothing stored.
    record = tap.records[-1]
    assert type(record) is RiskCheckRecord
    record.verdict["engine_version"] = "tap-mutated"
    receipt = repository.lookup(unit.request)
    assert receipt is not None
    assert receipt.records[-1].to_json() == unit.records[-1].to_json()


@pytest.mark.parametrize(
    "error", [AuditWriteError("sink down"), OSError("disk full")], ids=["audit", "other"]
)
def test_a_raising_tap_aborts_the_swap_and_raises_an_audit_write_error(error: Exception) -> None:
    case = _case()
    calls: list[ChainedRecord] = []

    def broken(record: ChainedRecord) -> None:
        calls.append(record)
        if len(calls) == 2:
            raise error

    repository = _tapped_repository(case, TapSpy(probe=broken))
    unit = _two_record_unit(repository, case)
    root = repository._capture_root()
    with pytest.raises(AuditWriteError) as raised:
        repository.commit(unit)
    assert (raised.value is error) is isinstance(error, AuditWriteError)
    assert len(calls) == 2
    assert repository._capture_root() is root
    assert repository.lookup(unit.request) is None


def test_the_tap_is_not_called_for_a_stale_unit_and_must_be_an_audit_sink() -> None:
    case = _case()
    tap = TapSpy()
    repository = _tapped_repository(case, tap)
    unit = _two_record_unit(repository, case)
    moved = replace(unit, expected=replace(unit.expected, revision=unit.expected.revision + 1))
    assert isinstance(repository.commit(moved), Stale)
    assert tap.records == []
    with pytest.raises(InvalidCommit, match="AuditSink"):
        MemoryRiskRepository(
            states=(case[3],),
            ledgers=(empty_ledger(case[0].book),),
            clock_config=_clock_config(),
            audit_tap=object(),  # type: ignore[arg-type]
        )
