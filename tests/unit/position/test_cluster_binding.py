"""PM-7 reads actual P4 cluster use/cap and preserves review and break-even protection.

K19 removes automatic cluster reduction. These tests keep exact P4 binding/UNKNOWN cases,
BTC-shock and drift review goldens, P4 entry blocking and PP9 no-entry/no-loosening controls.
Existing cap excess is never claimed repaired by an action that is no longer produced.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.position.support import FILL_NS, HOUR_NS, make_facts, make_filters, make_profile
from tests.unit.position.support import make_state as fill_state
from tests.unit.risk.book_support import (
    CRYPTO,
    EQUITY,
    LIMITS,
    LONG,
    PRICE,
    SHORT,
    book_inputs,
    coin_spec,
    held,
    make_terms,
)
from tests.unit.risk.input_support import (
    make_account,
    make_coin_m_spec,
    make_pool,
    make_working_entry,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.manage_cluster import (
    ClusterBinding,
    ClusterUnknown,
    ClusterUnknownReason,
    bind_cluster,
    cluster_cap,
    member_key,
)
from trader_domain.manage_eval import decide_manage, observe_mark, side_sign
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    BreakEvenSpec,
    ExitCategory,
    ManageAction,
    ManageDecision,
    ManageReason,
)
from trader_domain.risk_book import (
    BookError,
    BookMetrics,
    BookTerms,
    CapHeadroom,
    RiskScope,
    book_exposures,
    book_metrics,
    cap_candidate,
    cap_headroom,
    equity_for_sizing,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import HeldPosition, PoolBalance, RiskInputs, WorkingEntry
from trader_domain.risk_intent import ENTRY_ACTIONS, IntentAction, OrderKind
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
ZERO: Final = Decimal(0)
TERMS: Final = make_terms()
BINANCE: Final = RiskScope.of_venue(VenueId.BINANCE)
COINS: Final = (*CRYPTO, "XAU")
SPECS: Final = {coin: coin_spec(coin) for coin in COINS}
ENTRY: Final = D("100.00")
RISK_DISTANCE: Final = D("5.00")
MARGIN_PER_UNIT: Final = D(50)
"""The isolated wallet of a leg per unit: its notional at 100 and leverage 2."""
CAP: Final = D(100)
"""0.010 x 10,000 USD, written out; ``test_the_cap_is_the_p4_correlation_limit`` pins it to P4."""
BE_LEVEL: Final = D("100.27")
"""100 x (1 + 0.0012 + 0.1 x 1.5 / 100): the break-even of the standard facts."""
NET_KEY: Final = "risk.limits.max_net_exposure_fraction"
CLUSTER_KEY: Final = "risk.limits.max_cluster_risk_fraction"
COIN_M: Final = make_coin_m_spec(underlying_sub_types=None)
"""BTCUSD_PERP: contract size 100 USD, margined in BTC (at 100 one contract is one BTC)."""
COIN_M_WALLET_PER_CONTRACT: Final = D("0.5")
"""The isolated BTC wallet of a COIN-M leg per contract (100 USD at leverage 2, at 100)."""
BTC_PRICE: Final = D(100_000)


@dataclass(frozen=True, slots=True)
class Leg:
    """One open position: a coin, a quantity, its mark, its side and its stop
    (``None``: the entry stop, 5 on the loss side of 100); ``stop_known`` False: the book knows
    no stop for it; ``inverse``: the COIN-M BTCUSD_PERP (``coin`` BTC, quantity in contracts)."""

    coin: str
    quantity: Decimal
    mark: Decimal = ENTRY
    side: PositionDirection = LONG
    stop: Decimal | None = None
    stop_known: bool = True
    inverse: bool = False

    @property
    def entry_stop(self) -> Decimal:
        return ENTRY - side_sign(self.side) * RISK_DISTANCE

    @property
    def stop_in_force(self) -> Decimal:
        return self.entry_stop if self.stop is None else self.stop

    @property
    def instrument(self) -> InstrumentKey:
        return COIN_M.key if self.inverse else SPECS[self.coin].key

    @property
    def key(self) -> str:
        return member_key(self.instrument, self.side)


def coin_pool(wallet: Decimal) -> PoolBalance:
    """The BTC pool of the COIN-M segment holding ``wallet`` BTC (``test_book.coin_pool``)."""
    return make_pool(
        venue=ContractVenue.COIN_M,
        asset="BTC",
        wallet_balance=wallet,
        margin_balance=wallet,
        available_balance=wallet,
    )


def _held(leg: Leg) -> HeldPosition:
    stop = leg.stop_in_force if leg.stop_known else None
    if leg.inverse:
        return held(
            COIN_M,
            direction=leg.side,
            quantity=leg.quantity,
            entry_price=ENTRY,
            isolated_wallet=leg.quantity * COIN_M_WALLET_PER_CONTRACT,
            stop_price=stop,
        )
    return held(
        SPECS[leg.coin],
        direction=leg.side,
        quantity=leg.quantity,
        entry_price=ENTRY,
        isolated_wallet=leg.quantity * MARGIN_PER_UNIT,
        stop_price=stop,
    )


def inputs_of(
    legs: Sequence[Leg],
    entries: Sequence[WorkingEntry] = (),
    *,
    coin_wallet: Decimal | None = None,
    marks: Mapping[InstrumentKey, Decimal] | None = None,
) -> RiskInputs:
    """The P4 inputs of a book holding ``legs`` (every coin listed and priced; a held coin at its
    leg's mark, any other instrument of ``marks`` at its mark there) and the working entries
    ``entries``; ``coin_wallet``: a BTC pool of the COIN-M segment holding that many BTC (and
    BTCUSD_PERP listed)."""
    pools: tuple[PoolBalance, ...] = (make_pool(),)
    specs = list(SPECS.values())
    if coin_wallet is not None:
        pools = (make_pool(), coin_pool(coin_wallet))
        specs.append(COIN_M)
    account = make_account(
        pools=pools,
        positions=tuple(_held(leg) for leg in legs),
        working_entries=tuple(entries),
    )
    prices = {**(marks or {}), **{leg.instrument: leg.mark for leg in legs}}
    return book_inputs(specs, accounts=(account,), prices=prices)


def metrics_of(inputs: RiskInputs, terms: BookTerms = TERMS) -> BookMetrics:
    """The real P4 metrics of the Binance scope."""
    equity = equity_for_sizing(inputs, BINANCE, terms)
    return book_metrics(scope=BINANCE, equity=equity, exposures=book_exposures(inputs, terms))


def book_of(
    legs: Sequence[Leg],
    entries: Sequence[WorkingEntry] = (),
    *,
    coin_wallet: Decimal | None = None,
    marks: Mapping[InstrumentKey, Decimal] | None = None,
) -> BookMetrics:
    return metrics_of(inputs_of(legs, entries, coin_wallet=coin_wallet, marks=marks))


def bind(metrics: BookMetrics | None, leg: Leg) -> ClusterBinding | ClusterUnknown:
    return bind_cluster(metrics, LIMITS, instrument=leg.instrument, side=leg.side)


def bound(metrics: BookMetrics, leg: Leg) -> ClusterBinding:
    binding = bind(metrics, leg)
    assert isinstance(binding, ClusterBinding), binding
    return binding


def decide(binding: ClusterBinding, leg: Leg, *, shock: bool = False) -> ManageDecision:
    """Evaluate P4-bound drift/shock facts; ordinary break-even starts later at 2R."""
    profile = make_profile(
        side=leg.side,
        entry_price=ENTRY,
        stop=leg.entry_stop,
        quantity=leg.quantity,
        break_even=BreakEvenSpec(trigger_r=D(2)),
    )
    now = FILL_NS + HOUR_NS
    state = observe_mark(
        fill_state(profile, stop=leg.stop_in_force), profile, mark=leg.mark, at_ns=now
    )
    facts = binding.manage_facts(make_facts(now_ns=now, mark=leg.mark, btc_shock_down=shock))
    return decide_manage(profile, state, facts, make_filters())


def after(legs: Sequence[Leg], decisions: Sequence[ManageDecision]) -> tuple[Leg, ...]:
    """The legs once every decision has filled: a CLOSE removes its leg, a REDUCE shrinks it, a
    TIGHTEN_STOP moves its stop."""
    left: list[Leg] = []
    for leg, decision in zip(legs, decisions, strict=True):
        if decision.cover_quantity == 0:
            assert ManageAction.CLOSE in decision.action_set()
            continue
        left.append(replace(leg, quantity=decision.cover_quantity, stop=decision.stop_after))
    return tuple(left)


def cap_rows(inputs: RiskInputs, coin: str) -> tuple[CapHeadroom, ...]:
    """The real ``cap_headroom`` of the book against one more long unit of ``coin``."""
    candidate = cap_candidate(
        inputs,
        SPECS[coin],
        TERMS,
        side=LONG,
        order_kind=OrderKind.LIMIT,
        entry_price=PRICE,
        unit_loss=D(5),
        margin_type=MarginType.ISOLATED,
        leverage=5,
    )
    return cap_headroom(metrics_of(inputs), candidate, LIMITS, base_equity=EQUITY)


def cap_row(rows: Sequence[CapHeadroom], key: str) -> CapHeadroom:
    (found,) = [row for row in rows if row.key == key]
    return found


def steps_of(decision: ManageDecision) -> list[tuple[ManageAction, ManageReason]]:
    return [(step.action, step.reason) for step in decision.steps]


ETH_AT_1R: Final = Leg("ETH", D("2.000"), mark=D("105.00"))
SOL_FLAT: Final = Leg("SOL", D("2.000"))


DRIFT_LEGS: Final = (
    Leg("ETH", D("8.000"), mark=D("105.00")),
    Leg("SOL", D("5.000")),
)
"""ETH risks 80 and SOL 25: 105 USD in a cluster capped at 100."""


# --- the P4 values the binding reads ---------------------------------------------------------


def test_the_cap_is_the_p4_correlation_limit() -> None:
    """The binding's use and cap are the ``used`` and ``limit`` of ``cap_headroom``'s cluster
    row for the same book (the row P4 answers LIMIT_CORRELATION with), not the open-risk row's."""
    legs = (Leg("ETH", D("8.000"), mark=D("105.00")), Leg("SOL", D("5.000")), Leg("XAU", D(3)))
    inputs = inputs_of(legs)
    metrics = metrics_of(inputs)
    binding = bound(metrics, legs[0])
    row = cap_row(cap_rows(inputs, "ETH"), CLUSTER_KEY)
    assert row.code is RiskCode.LIMIT_CORRELATION
    assert row.max_quantity == 0
    assert (binding.used, binding.cap) == (row.used, row.limit) == (D(105), CAP)
    assert binding.cap == cluster_cap(metrics, LIMITS)
    assert binding.excess == D(5)
    assert binding.cluster == TERMS.cluster_of("ETH") == "AVAX"
    assert metrics.open_risk == D(120)  # the gold leg counts in the open risk only
    gold = bound(metrics, legs[2])
    assert (gold.cluster, gold.used, gold.cluster_longs) == ("XAU", D(15), 1)
    assert not gold.cluster_cap_drift


def test_a_zero_risk_position_still_counts_as_a_cluster_long() -> None:
    """P4 assigns zero risk but the actual position still counts among the open cluster longs."""
    stops = {(coin, side): D("0.30") for coin in COINS for side in (LONG, SHORT)}
    terms = make_terms(stress_moves={**stops, ("SOL", LONG): D(0)})
    sol = replace(SOL_FLAT, stop_known=False)
    legs = (DRIFT_LEGS[0], replace(DRIFT_LEGS[0], coin="XRP"), sol)
    metrics = metrics_of(inputs_of(legs), terms)
    (row,) = [item for item in metrics.exposures if item.symbol == "SOLUSDT"]
    assert row.risk == 0
    binding = bound(metrics, legs[0])
    assert (binding.cluster_longs, binding.used) == (3, D(160))


# --- goldens: BTC SHOCK_DOWN ------------------------------------------------------------------


def test_a_btc_shock_with_two_cluster_longs_moves_only_the_one_at_one_r() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    metrics = book_of(legs)
    first, second = (bound(metrics, leg) for leg in legs)
    assert (first.cluster_longs, second.cluster_longs) == (2, 2)
    assert not first.cluster_cap_drift
    moved = decide(first, legs[0], shock=True)
    assert steps_of(moved) == [(ManageAction.TIGHTEN_STOP, ManageReason.BTC_SHOCK_TIGHTEN)]
    assert moved.stop_after == BE_LEVEL
    assert moved.review_requested is None
    unchanged = decide(second, legs[1], shock=True)
    assert unchanged.is_hold
    assert unchanged.stop_after == D("95.00")
    assert decide(first, legs[0], shock=False).is_hold


@pytest.mark.parametrize(
    "other",
    [
        Leg("SOL", D("2.000"), side=SHORT),  # a short of the cluster
        Leg("XAU", D("2.000")),  # a long of another cluster
    ],
)
def test_a_btc_shock_needs_a_second_long_of_the_same_cluster(other: Leg) -> None:
    legs = (ETH_AT_1R, other)
    binding = bound(book_of(legs), ETH_AT_1R)
    assert binding.cluster_longs == 1
    assert decide(binding, ETH_AT_1R, shock=True).is_hold


def test_a_working_entry_counts_in_the_use_but_not_the_open_longs() -> None:
    """A resting long entry on SOL (10 units, stop 5 away: 50 USD) is a row of the cluster, so it
    lifts the use above the cap, but only an open position is managed."""
    entry = make_working_entry(
        symbol="SOLUSDT", quantity=D("10.000"), price=ENTRY, stop_price=D("95.00")
    )
    leg = Leg("ETH", D("6.000"), mark=D("105.00"))
    binding = bound(book_of((leg,), (entry,)), leg)
    assert (binding.used, binding.cluster_longs) == (D(110), 1)
    assert binding.cluster_cap_drift


# --- goldens: the cluster-cap drift -----------------------------------------------------------


def test_a_cap_drift_asks_for_a_review_and_break_even_only() -> None:
    metrics = book_of(DRIFT_LEGS)
    first, second = (bound(metrics, leg) for leg in DRIFT_LEGS)
    assert first.cluster_cap_drift
    assert second.cluster_cap_drift
    at_one_r = decide(first, DRIFT_LEGS[0])
    assert steps_of(at_one_r) == [(ManageAction.TIGHTEN_STOP, ManageReason.CLUSTER_DRIFT_TIGHTEN)]
    assert at_one_r.stop_after == BE_LEVEL
    assert at_one_r.review_requested is ExitCategory.PORTFOLIO_RISK
    assert at_one_r.cover_quantity == D("8.000")
    below = decide(second, DRIFT_LEGS[1])
    assert below.is_hold
    assert below.review_requested is ExitCategory.PORTFOLIO_RISK


def test_a_cluster_exactly_at_its_cap_has_not_drifted() -> None:
    legs = (DRIFT_LEGS[0], replace(DRIFT_LEGS[1], quantity=D("4.000")))
    binding = bound(book_of(legs), legs[0])
    assert (binding.used, binding.excess) == (CAP, D(0))
    assert not binding.cluster_cap_drift
    decision = decide(binding, legs[0])
    assert decision.is_hold
    assert decision.review_requested is None


def test_a_drift_never_reduces_however_large_its_excess() -> None:
    legs = (replace(DRIFT_LEGS[0], quantity=D("20.000")), DRIFT_LEGS[1])
    metrics = book_of(legs)
    for leg in legs:
        binding = bound(metrics, leg)
        assert binding.excess == D(125)
        decision = decide(binding, leg)
        assert not decision.action_set() & {ManageAction.REDUCE, ManageAction.CLOSE}
        assert decision.cover_quantity == leg.quantity


# --- historical P4 collateral facts and large working-entry drift ------------------------------


@pytest.mark.parametrize(
    ("contracts", "used"),
    [(50, D(250)), (20, D(1000))],
)
def test_a_hedged_pool_keeps_the_actual_p4_cluster_use(contracts: int, used: Decimal) -> None:
    """The historical pool's hedge affects P4's actual use; the binding never selects an exit."""
    short = held(
        COIN_M,
        direction=SHORT,
        quantity=D(contracts),
        entry_price=BTC_PRICE,
        isolated_wallet=D("0.01"),
        stop_price=D(105_000),
    )
    pools = (make_pool(), coin_pool(D("0.05")))

    def inputs(*positions: HeldPosition) -> RiskInputs:
        account = make_account(pools=pools, positions=positions)
        return book_inputs([COIN_M], accounts=(account,), prices={COIN_M.key: BTC_PRICE})

    metrics = metrics_of(inputs(short))
    assert (metrics.equity, cluster_cap(metrics, LIMITS)) == (D(15_000), D(150))
    assert metrics.clusters["AVAX"] == used
    binding = bind_cluster(
        metrics,
        LIMITS,
        instrument=COIN_M.key,
        side=SHORT,
    )
    assert isinstance(binding, ClusterBinding)
    assert binding.cluster_cap_drift
    closed = metrics_of(inputs())
    assert closed.clusters["AVAX"] == D(1500) > used  # what the reduction would have done


def test_a_large_working_entry_drift_requests_review_without_reducing_the_position() -> None:
    """P4 includes working entries; the held position still receives only protection."""
    entry = make_working_entry(
        symbol="SOLUSDT", quantity=D("30.000"), price=ENTRY, stop_price=D("95.00")
    )
    leg = Leg("ETH", D("1.000"), mark=D("105.00"))
    binding = bound(book_of((leg,), (entry,)), leg)
    assert (binding.used, binding.excess) == (D(160), D(60))
    decision = decide(binding, leg)
    assert steps_of(decision) == [(ManageAction.TIGHTEN_STOP, ManageReason.CLUSTER_DRIFT_TIGHTEN)]
    assert decision.review_requested is ExitCategory.PORTFOLIO_RISK
    assert decision.cover_quantity == leg.quantity


# --- what is not known is said ----------------------------------------------------------------


def test_a_book_that_cannot_be_formed_gives_no_fact() -> None:
    """P4 refuses a coin of no cluster (STATS_UNAVAILABLE): there are no metrics, and the binding
    says so instead of reading an empty cluster."""
    legs = (ETH_AT_1R, SOL_FLAT)
    without_eth = make_terms(clusters=(("AVAX", "BTC", "SOL", "XRP"), ("XAU",)))
    with pytest.raises(BookError) as raised:
        metrics_of(inputs_of(legs), without_eth)
    assert raised.value.code is RiskCode.STATS_UNAVAILABLE
    unknown = bind(None, ETH_AT_1R)
    assert unknown == ClusterUnknown(ClusterUnknownReason.BOOK_UNAVAILABLE)
    assert not hasattr(unknown, "manage_facts")
    assert not hasattr(unknown, "cluster_longs")


@pytest.mark.parametrize(
    "asked",
    [
        Leg("XRP", D("2.000")),  # an instrument without a position
        Leg("ETH", D("2.000"), side=SHORT),  # the other side of a held instrument
    ],
)
def test_a_position_the_book_does_not_hold_gives_no_fact(asked: Leg) -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    unknown = bind(book_of(legs), asked)
    assert unknown == ClusterUnknown(ClusterUnknownReason.POSITION_NOT_IN_BOOK)


def test_a_position_outside_the_scope_gives_no_fact() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    inputs = inputs_of(legs)
    bybit = book_metrics(
        scope=RiskScope.of_venue(VenueId.BYBIT),
        equity=EQUITY,
        exposures=book_exposures(inputs, TERMS),
    )
    assert bybit.exposures == ()
    unknown = bind(bybit, ETH_AT_1R)
    assert unknown == ClusterUnknown(ClusterUnknownReason.POSITION_NOT_IN_BOOK)


def test_metrics_without_the_cluster_sum_give_no_fact() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    metrics = book_of(legs)
    only_gold = replace(metrics, clusters={"XAU": D(1)})
    unknown = bind(only_gold, ETH_AT_1R)
    assert unknown == ClusterUnknown(ClusterUnknownReason.CLUSTER_NOT_IN_BOOK)


def test_the_inputs_are_checked() -> None:
    with pytest.raises(ValueError, match="LONG or SHORT"):
        member_key(ETH_AT_1R.instrument, PositionDirection.FLAT)
    with pytest.raises(TypeError, match="InstrumentKey"):
        member_key("USD_M:ETHUSDT", LONG)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="ClusterUnknownReason"):
        ClusterUnknown("BOOK_UNAVAILABLE")  # type: ignore[arg-type]


# --- PP-9 ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Book:
    """A P4 book, a correlated extra long, BTC shock and optional historical coin-pool rows."""

    legs: tuple[Leg, ...]
    extra: Leg
    shock: bool
    entries: tuple[WorkingEntry, ...]
    coin_wallet: Decimal | None

    @property
    def marks(self) -> Mapping[InstrumentKey, Decimal]:
        """The marks of every held instrument and of the extra long, kept after an exit so the
        coin index (and so the equity) is the same before and after."""
        return {leg.instrument: leg.mark for leg in (*self.legs, self.extra)}

    def inputs(self, legs: Sequence[Leg]) -> RiskInputs:
        return inputs_of(legs, self.entries, coin_wallet=self.coin_wallet, marks=self.marks)


@st.composite
def _leg(
    draw: st.DrawFn, coin: str, *, side: PositionDirection | None = None, inverse: bool = False
) -> Leg:
    """A leg of 0.5 to 20 units (1 to 20 contracts for COIN-M) whose mark lies 0.20 to 20.00 on
    the profit side of its stop."""
    chosen = side or draw(st.sampled_from([LONG, LONG, LONG, SHORT]))
    sign = side_sign(chosen)
    stop = ENTRY - sign * RISK_DISTANCE
    quantity = D(draw(st.integers(1, 20))) if inverse else D(draw(st.integers(500, 20_000))) / 1000
    return Leg(
        coin,
        quantity,
        mark=stop + sign * D(draw(st.integers(20, 2_000))) / 100,
        side=chosen,
        inverse=inverse,
    )


@st.composite
def books(draw: st.DrawFn, *, hedge: bool = False) -> Book:
    """Two to five linear positions on distinct coins (the crypto cluster and gold), one more long
    on a free crypto coin (the added correlated exposure) and the BTC shock; and
    maybe a COIN-M BTCUSD_PERP leg on a BTC pool (often a short hedging it to within 0 to 2 BTC,
    else up to 40 BTC of collateral), and a working entry on a coin no leg holds. With the pool,
    BTCUSDT is neither held nor the extra long, so the BTC index is the one the COIN-M leg's mark
    gives, before and after. ``hedge``: always that COIN-M short hedging its pool to within 0 to
    2 BTC. Management only protects and asks for review, retaining P4's actual pool exposure."""
    coin_m = hedge or draw(st.booleans())
    free = tuple(coin for coin in CRYPTO if not (coin_m and coin == "BTC"))
    crypto = draw(st.permutations(free))
    coins = draw(st.permutations((*crypto[1:], "XAU")))[: draw(st.integers(2, 5))]
    legs = tuple(draw(_leg(coin)) for coin in coins)
    wallet = None
    if coin_m:
        side = SHORT if hedge else draw(st.sampled_from([LONG, SHORT]))
        inverse = draw(_leg("BTC", side=side, inverse=True))
        # Often a short that hedges the pool to within a BTC or two (a small collateral row).
        hedged = inverse.quantity if inverse.side is SHORT else ZERO
        small = st.integers(0, 2)
        gap = draw(small if hedge else st.one_of(small, st.integers(0, 40)))
        wallet = max(D(1), hedged + gap)
        legs = (*legs, inverse)
    unused = [coin for coin in (*crypto[1:], "XAU") if coin not in coins]
    entries: tuple[WorkingEntry, ...] = ()
    with_entry: bool = draw(st.booleans())
    if unused and with_entry:
        side = draw(st.sampled_from([LONG, SHORT]))
        entries = (
            make_working_entry(
                symbol=f"{draw(st.sampled_from(unused))}USDT",
                direction=side,
                quantity=D(draw(st.integers(500, 20_000))) / 1000,
                price=ENTRY,
                stop_price=ENTRY - side_sign(side) * RISK_DISTANCE,
            ),
        )
    return Book(
        legs=legs,
        extra=draw(_leg(crypto[0], side=LONG)),
        shock=draw(st.booleans()),
        entries=entries,
        coin_wallet=wallet,
    )


def _decisions(
    legs: Sequence[Leg], metrics: BookMetrics, *, shock: bool
) -> tuple[list[ClusterBinding], list[ManageDecision]]:
    bindings = [bound(metrics, leg) for leg in legs]
    decisions = [
        decide(binding, leg, shock=shock) for binding, leg in zip(bindings, legs, strict=True)
    ]
    return bindings, decisions


def _assert_no_entry(leg: Leg, decision: ManageDecision) -> None:
    for step in decision.steps:
        intent = INTENT_ACTION_OF[step.action]
        assert intent not in ENTRY_ACTIONS
        assert intent is not IntentAction.ADD
        if step.quantity is not None:
            assert step.quantity <= leg.quantity
    assert decision.cover_quantity <= leg.quantity
    assert side_sign(leg.side) * (decision.stop_after - leg.stop_in_force) >= 0


def _assert_limits_held(
    before_rows: Sequence[CapHeadroom], after_rows: Sequence[CapHeadroom]
) -> None:
    """Every cap row: the limit is the same, a limit that held still holds; every cap but the
    signed net uses no more than before and allows at least as much (closing one leg of a hedge
    can raise ``|net|`` by P4's own definition, but never above a limit it was within)."""
    assert [row.key for row in after_rows] == [row.key for row in before_rows]
    for before, now in zip(before_rows, after_rows, strict=True):
        assert now.limit == before.limit
        if before.key == NET_KEY:
            if abs(before.used) <= before.limit:
                assert abs(now.used) <= now.limit, before.key
            continue
        assert now.used <= before.used, before.key
        if before.used <= before.limit:
            assert now.used <= now.limit, before.key
        if before.max_quantity is not None and now.max_quantity is not None:
            assert now.max_quantity >= before.max_quantity, before.key


@given(books())
def test_pp9_every_p4_limit_holds_after_the_decisions(book: Book) -> None:
    _assert_pp9(book)


@given(books(hedge=True))
def test_pp9_holds_when_a_coin_m_short_hedges_its_pool(book: Book) -> None:
    _assert_pp9(book)


def _assert_pp9(book: Book) -> None:
    legs = book.legs
    inputs = book.inputs(legs)
    metrics = metrics_of(inputs)
    bindings, decisions = _decisions(legs, metrics, shock=book.shock)
    for leg, decision in zip(legs, decisions, strict=True):
        _assert_no_entry(leg, decision)
        assert not decision.action_set() & {ManageAction.REDUCE, ManageAction.CLOSE}
        assert decision.cover_quantity == leg.quantity
    left = after(legs, decisions)
    inputs_after = book.inputs(left)
    metrics_after = metrics_of(inputs_after)
    assert metrics_after.equity == metrics.equity
    for coin in COINS:
        _assert_limits_held(cap_rows(inputs, coin), cap_rows(inputs_after, coin))
    assert metrics_after.long_side <= metrics.long_side
    assert metrics_after.short_side <= metrics.short_side
    for binding, decision in zip(bindings, decisions, strict=True):
        assert binding.used == metrics.clusters[binding.cluster]
        assert binding.cap == cluster_cap(metrics, LIMITS)
        assert binding.cluster_cap_drift == (binding.used > binding.cap)
        assert metrics_after.clusters.get(binding.cluster, D(0)) <= binding.used
        if binding.cluster_cap_drift:
            assert decision.review_requested is ExitCategory.PORTFOLIO_RISK


@given(books())
def test_pp9_more_correlated_exposure_never_loosens_a_decision(book: Book) -> None:
    legs, extra, shock = book.legs, book.extra, book.shock
    metrics = metrics_of(book.inputs(legs))
    bindings, decisions = _decisions(legs, metrics, shock=shock)
    more = (*legs, extra)
    metrics_more = metrics_of(book.inputs(more))
    for leg, binding, decision in zip(legs, bindings, decisions, strict=True):
        binding_more = bound(metrics_more, leg)
        if binding.cluster != TERMS.cluster_of(extra.coin):
            assert binding_more == binding
            continue
        assert binding_more.cluster_longs == binding.cluster_longs + 1
        assert binding_more.used > binding.used
        assert binding_more.cluster_cap_drift >= binding.cluster_cap_drift
        decision_more = decide(binding_more, leg, shock=shock)
        _assert_no_entry(leg, decision_more)
        assert decision_more.cover_quantity <= decision.cover_quantity
        assert side_sign(leg.side) * (decision_more.stop_after - decision.stop_after) >= 0
        if decision.review_requested is not None:
            assert decision_more.review_requested is decision.review_requested


def test_risk_wire_codes_and_entry_action_boundary_are_explicit() -> None:
    correlation: str = "RISK.LIMIT_CORRELATION"
    unavailable: str = "RISK.STATS_UNAVAILABLE"
    assert correlation == RiskCode.LIMIT_CORRELATION
    assert unavailable == RiskCode.STATS_UNAVAILABLE
    assert frozenset({"ENTER_LONG", "ENTER_SHORT", "ADD", "REPLACE_ENTRY"}) == ENTRY_ACTIONS
