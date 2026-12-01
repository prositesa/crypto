"""OP15 PM-7 bound to the P4 book (``manage_cluster.bind_cluster``) and property PP-9.

Every book here is a real P4 book: ``RiskInputs`` of the risk builders (``book_support``), rows by
``book_exposures``, sums by ``book_metrics``, the limits of the registry defaults
(``max_cluster_risk_fraction`` 0.010 of the 10,000 USD paper equity: a cluster cap of 100 USD) and
the clusters of task R5 over the test matrix (the five crypto coins are one cluster, labelled
``AVAX``; gold is alone). A leg is an ISOLATED position entered at 100 with its stop 5 away, no
fee, so its P4 risk is ``quantity x |mark - stop|``. All numbers are SYNTHETIC.

* Goldens: BTC SHOCK_DOWN with two longs of one cluster; a cap drift without and with
  ``auto_reduce``; the reduction order (worst remaining R per unit of contribution first) until
  the cluster is under its cap in the book P4 recomputes; what is not known is said.
* COIN-M: a BTCUSD_PERP position (contract size 100 USD, margined in a BTC pool) is ``linked``,
  never a member: P4 holds its price exposure in the pool's COLLATERAL row, so reducing a short
  that hedges the pool's coins raises the cluster's use (the measured case of review r1: a
  0.05 BTC pool at 100,000 with a 50-contract short uses 250 USD, closed 1,500). When the members
  cannot cover the excess (the rest is collateral, a working entry or a linked position), no share
  is given at all.
* PP-9: after the decisions built from the derived facts are applied to the book and P4 computes
  it again, no cap of ``cap_headroom`` uses more than before and every limit that held holds (the
  signed net cap too: ``|net|`` within its limit before stays within it, and no exit raises the
  long side or the short side), and with ``auto_reduce`` every cluster whose reduction is not
  withheld is within its cap; metamorphic: one more correlated long never loosens a decision (no
  entry, a stop at least as tight, a cover at most as large). The books may hold a COIN-M leg on a
  BTC pool (collateral) and a working entry.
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
    ReduceWithheld,
    bind_cluster,
    cluster_cap,
    member_key,
)
from trader_domain.manage_eval import decide_manage, observe_mark, side_sign
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    BreakEvenSpec,
    ClusterMember,
    ClusterPolicy,
    ExitCategory,
    HoldNote,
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
    """One open position: a coin, a quantity, its mark, its side, its remaining R and its stop
    (``None``: the entry stop, 5 on the loss side of 100); ``stop_known`` False: the book knows
    no stop for it; ``inverse``: the COIN-M BTCUSD_PERP (``coin`` BTC, quantity in contracts)."""

    coin: str
    quantity: Decimal
    mark: Decimal = ENTRY
    side: PositionDirection = LONG
    remaining_r: Decimal = ZERO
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


def ranks(legs: Sequence[Leg]) -> Mapping[str, Decimal]:
    return {leg.key: leg.remaining_r for leg in legs}


def bind(
    metrics: BookMetrics | None,
    leg: Leg,
    legs: Sequence[Leg],
    *,
    auto_reduce: bool = False,
) -> ClusterBinding | ClusterUnknown:
    return bind_cluster(
        metrics,
        LIMITS,
        instrument=leg.instrument,
        side=leg.side,
        remaining_r=ranks(legs),
        auto_reduce=auto_reduce,
    )


def bound(
    metrics: BookMetrics, leg: Leg, legs: Sequence[Leg], *, auto_reduce: bool = False
) -> ClusterBinding:
    binding = bind(metrics, leg, legs, auto_reduce=auto_reduce)
    assert isinstance(binding, ClusterBinding), binding
    return binding


def decide(
    binding: ClusterBinding, leg: Leg, *, auto_reduce: bool = False, shock: bool = False
) -> ManageDecision:
    """``decide_manage`` for ``leg`` with the derived cluster facts: the plain break-even only at
    2R (so a move at +1R is the cluster's), one quiet hour after the fill."""
    profile = make_profile(
        side=leg.side,
        entry_price=ENTRY,
        stop=leg.entry_stop,
        quantity=leg.quantity,
        break_even=BreakEvenSpec(trigger_r=D(2)),
        cluster=ClusterPolicy(auto_reduce=auto_reduce),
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
    Leg("ETH", D("8.000"), mark=D("105.00"), remaining_r=D("0.4")),
    Leg("SOL", D("5.000"), remaining_r=D("0.2")),
)
"""ETH risks 80 and SOL 25: 105 USD in a cluster capped at 100. Per unit of contribution ETH
(0.4 / 80) is worse than SOL (0.2 / 25), though SOL's remaining R alone is the lower one."""


# --- the P4 values the binding reads ---------------------------------------------------------


def test_the_cap_is_the_p4_correlation_limit() -> None:
    """The binding's use and cap are the ``used`` and ``limit`` of ``cap_headroom``'s cluster
    row for the same book (the row P4 answers LIMIT_CORRELATION with), not the open-risk row's."""
    legs = (Leg("ETH", D("8.000"), mark=D("105.00")), Leg("SOL", D("5.000")), Leg("XAU", D(3)))
    inputs = inputs_of(legs)
    metrics = metrics_of(inputs)
    binding = bound(metrics, legs[0], legs)
    row = cap_row(cap_rows(inputs, "ETH"), CLUSTER_KEY)
    assert row.code is RiskCode.LIMIT_CORRELATION
    assert (binding.used, binding.cap) == (row.used, row.limit) == (D(105), CAP)
    assert binding.cap == cluster_cap(metrics, LIMITS)
    assert binding.excess == D(5)
    assert binding.cluster == TERMS.cluster_of("ETH") == "AVAX"
    assert metrics.open_risk == D(120)  # the gold leg counts in the open risk only
    gold = bound(metrics, legs[2], legs)
    assert (gold.cluster, gold.used, gold.cluster_longs) == ("XAU", D(15), 1)
    assert not gold.cluster_cap_drift
    assert [member.key for member in gold.members] == [legs[2].key]


def test_the_members_carry_the_p4_risk_and_the_given_remaining_r() -> None:
    legs = (
        Leg("ETH", D("8.000"), mark=D("105.00"), remaining_r=D("0.4")),
        Leg("SOL", D("5.000"), side=SHORT, remaining_r=D("-0.2")),
        Leg("XAU", D("3.000")),
    )
    metrics = book_of(legs)
    binding = bound(metrics, legs[0], legs)
    assert binding.members == (
        ClusterMember(key="USD_M:ETHUSDT:LONG", remaining_r=D("0.4"), contribution=D(80)),
        ClusterMember(key="USD_M:SOLUSDT:SHORT", remaining_r=D("-0.2"), contribution=D(25)),
    )
    for member in binding.members:
        (row,) = [
            item
            for item in metrics.exposures
            if item.key is not None and member_key(item.key, item.side) == member.key
        ]
        assert member.contribution == row.risk
    assert binding.cluster_longs == 1  # the short is a member, not a long
    assert binding.unranked == ()


def test_a_position_without_risk_is_a_long_but_no_member() -> None:
    """A long with no known stop on a coin whose stress move is zero risks nothing by P4's rule
    (``|N| x s``): reducing it cannot lower the cluster's use, so the reduction leaves it out."""
    stops = {(coin, side): D("0.30") for coin in COINS for side in (LONG, SHORT)}
    terms = make_terms(stress_moves={**stops, ("SOL", LONG): D(0)})
    sol = replace(SOL_FLAT, stop_known=False)
    legs = (DRIFT_LEGS[0], replace(DRIFT_LEGS[0], coin="XRP", remaining_r=D(1)), sol)
    metrics = metrics_of(inputs_of(legs), terms)
    (row,) = [item for item in metrics.exposures if item.symbol == "SOLUSDT"]
    assert row.risk == 0
    binding = bound(metrics, legs[0], legs, auto_reduce=True)
    assert (binding.cluster_longs, binding.used) == (3, D(160))
    assert [member.key for member in binding.members] == [legs[0].key, legs[1].key]
    assert binding.cluster_reduce == D("0.75")  # 60 of its own 80; XRP is better per unit
    assert bound(metrics, sol, legs, auto_reduce=True).cluster_reduce is None


# --- goldens: BTC SHOCK_DOWN ------------------------------------------------------------------


def test_a_btc_shock_with_two_cluster_longs_moves_only_the_one_at_one_r() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    metrics = book_of(legs)
    first, second = (bound(metrics, leg, legs) for leg in legs)
    assert (first.cluster_longs, second.cluster_longs) == (2, 2)
    assert not first.cluster_cap_drift
    assert first.cluster_reduce is None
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
    binding = bound(book_of(legs), ETH_AT_1R, legs)
    assert binding.cluster_longs == 1
    assert decide(binding, ETH_AT_1R, shock=True).is_hold


def test_a_working_entry_counts_in_the_use_and_is_neither_a_long_nor_a_member() -> None:
    """A resting long entry on SOL (10 units, stop 5 away: 50 USD) is a row of the cluster, so it
    lifts the use above the cap, but only an open position is managed."""
    entry = make_working_entry(
        symbol="SOLUSDT", quantity=D("10.000"), price=ENTRY, stop_price=D("95.00")
    )
    leg = Leg("ETH", D("6.000"), mark=D("105.00"))
    binding = bound(book_of((leg,), (entry,)), leg, (leg,), auto_reduce=True)
    assert (binding.used, binding.cluster_longs) == (D(110), 1)
    assert binding.cluster_cap_drift
    assert [member.key for member in binding.members] == [leg.key]
    assert binding.cluster_reduce == D("0.166666666667")  # 10 of its own 60


# --- goldens: the cluster-cap drift -----------------------------------------------------------


def test_a_cap_drift_asks_for_a_review_and_break_even_only() -> None:
    metrics = book_of(DRIFT_LEGS)
    first, second = (bound(metrics, leg, DRIFT_LEGS) for leg in DRIFT_LEGS)
    assert first.cluster_cap_drift
    assert second.cluster_cap_drift
    assert (first.cluster_reduce, second.cluster_reduce) == (None, None)
    at_one_r = decide(first, DRIFT_LEGS[0])
    assert steps_of(at_one_r) == [(ManageAction.TIGHTEN_STOP, ManageReason.CLUSTER_DRIFT_TIGHTEN)]
    assert at_one_r.stop_after == BE_LEVEL
    assert at_one_r.review_requested is ExitCategory.PORTFOLIO_RISK
    assert at_one_r.cover_quantity == D("8.000")
    below = decide(second, DRIFT_LEGS[1])
    assert below.is_hold
    assert below.review_requested is ExitCategory.PORTFOLIO_RISK
    assert HoldNote.AUTO_REDUCE_OFF not in at_one_r.notes + below.notes


def test_a_cluster_exactly_at_its_cap_has_not_drifted() -> None:
    legs = (DRIFT_LEGS[0], replace(DRIFT_LEGS[1], quantity=D("4.000")))
    for auto_reduce in (False, True):
        binding = bound(book_of(legs), legs[0], legs, auto_reduce=auto_reduce)
        assert (binding.used, binding.excess) == (CAP, D(0))
        assert not binding.cluster_cap_drift
        assert binding.cluster_reduce is None
        decision = decide(binding, legs[0], auto_reduce=auto_reduce)
        assert decision.is_hold
        assert decision.review_requested is None


def test_auto_reduce_off_never_reduces_however_large_the_drift() -> None:
    legs = (replace(DRIFT_LEGS[0], quantity=D("20.000")), DRIFT_LEGS[1])
    metrics = book_of(legs)
    for leg in legs:
        binding = bound(metrics, leg, legs, auto_reduce=False)
        assert binding.excess == D(125)
        assert binding.cluster_reduce is None
        decision = decide(binding, leg, auto_reduce=False)
        assert not decision.action_set() & {ManageAction.REDUCE, ManageAction.CLOSE}
        assert decision.cover_quantity == leg.quantity


def test_auto_reduce_takes_the_worst_r_per_unit_of_contribution_first() -> None:
    metrics = book_of(DRIFT_LEGS)
    first, second = (bound(metrics, leg, DRIFT_LEGS, auto_reduce=True) for leg in DRIFT_LEGS)
    assert (first.cluster_reduce, second.cluster_reduce) == (D("0.0625"), None)  # 5 of ETH's 80
    reduced = decide(first, DRIFT_LEGS[0], auto_reduce=True)
    assert [(step.action, step.reason, step.quantity) for step in reduced.steps] == [
        (ManageAction.TIGHTEN_STOP, ManageReason.CLUSTER_DRIFT_TIGHTEN, D("8.000")),
        (ManageAction.REDUCE, ManageReason.CLUSTER_DRIFT_REDUCE, D("0.500")),
    ]
    assert reduced.cover_quantity == D("7.500")
    kept = decide(second, DRIFT_LEGS[1], auto_reduce=True)
    assert kept.is_hold
    assert kept.review_requested is ExitCategory.PORTFOLIO_RISK


def test_auto_reduce_goes_on_until_the_cluster_is_under_its_cap() -> None:
    """135 USD in the cluster: SOL (the worst per unit) closes whole (25), XRP gives the 10 left
    (a third of its 30, rounded up to the step), ETH keeps its size. P4 then counts 97.4946."""
    legs = (
        Leg("ETH", D("8.000"), mark=D("105.00"), remaining_r=D(1)),
        Leg("SOL", D("5.000"), remaining_r=D("-0.5")),
        Leg("XRP", D("6.000"), remaining_r=D("-0.3")),
    )
    metrics = book_of(legs)
    bindings = [bound(metrics, leg, legs, auto_reduce=True) for leg in legs]
    assert [binding.excess for binding in bindings] == [D(35)] * 3
    assert [binding.cluster_reduce for binding in bindings] == [None, D(1), D("0.333333333334")]
    decisions = [
        decide(binding, leg, auto_reduce=True) for binding, leg in zip(bindings, legs, strict=True)
    ]
    assert [decision.cover_quantity for decision in decisions] == [D("8.000"), D(0), D("3.999")]
    assert steps_of(decisions[1]) == [(ManageAction.CLOSE, ManageReason.CLUSTER_DRIFT_REDUCE)]
    assert (ManageAction.REDUCE, ManageReason.CLUSTER_DRIFT_REDUCE) in steps_of(decisions[2])
    left = after(legs, decisions)
    assert [leg.coin for leg in left] == ["ETH", "XRP"]
    again = book_of(left)
    # ETH's stop moved to break-even: 8 x (105 - 100.27) = 37.84; XRP: 3.999 x 5 = 19.995.
    assert again.clusters["AVAX"] == D("57.835")
    rebound = bound(again, left[0], left, auto_reduce=True)
    assert not rebound.cluster_cap_drift
    assert rebound.cluster_reduce is None
    # Sizes alone (the stops as they were): 80 + 19.995 is under the cap too.
    resized = book_of([replace(leg, stop=None) for leg in left])
    assert resized.clusters["AVAX"] == D("99.995")


def test_a_member_without_its_remaining_r_withholds_the_whole_reduction() -> None:
    metrics = book_of(DRIFT_LEGS)
    for leg in DRIFT_LEGS:
        binding = bind_cluster(
            metrics,
            LIMITS,
            instrument=leg.instrument,
            side=leg.side,
            remaining_r={DRIFT_LEGS[0].key: D("0.4")},
            auto_reduce=True,
        )
        assert isinstance(binding, ClusterBinding)
        assert binding.unranked == (DRIFT_LEGS[1].key,)
        assert binding.cluster_cap_drift
        assert binding.withheld is ReduceWithheld.UNRANKED_MEMBER
        assert binding.cluster_reduce is None
        decision = decide(binding, leg, auto_reduce=True)
        assert ManageAction.REDUCE not in decision.action_set()
        assert decision.review_requested is ExitCategory.PORTFOLIO_RISK


# --- goldens: COIN-M collateral and what the members cannot cover ---------------------------------


@pytest.mark.parametrize(
    ("contracts", "used"),
    [(50, D(250)), (20, D(1000))],
)
def test_a_coin_m_hedge_of_its_pool_is_linked_and_never_reduced(
    contracts: int, used: Decimal
) -> None:
    """The measured case of review r1: a 0.05 BTC pool at 100,000 (15,000 USD of equity, a cap of
    150) with an ISOLATED short of BTCUSD_PERP. Closing the short raises P4's use to 1,500 (the
    whole pool is then unhedged collateral), so the short is no member and nobody gets a share."""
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
    key = member_key(COIN_M.key, SHORT)
    binding = bind_cluster(
        metrics,
        LIMITS,
        instrument=COIN_M.key,
        side=SHORT,
        remaining_r={key: D(0)},
        auto_reduce=True,
    )
    assert isinstance(binding, ClusterBinding)
    assert binding.cluster_cap_drift
    assert (binding.linked, binding.members, binding.reducible) == ((key,), (), D(0))
    assert binding.withheld is ReduceWithheld.NOT_COVERABLE
    assert binding.cluster_reduce is None
    closed = metrics_of(inputs())
    assert closed.clusters["AVAX"] == D(1500) > used  # what the reduction would have done


COIN_M_HEDGE: Final = (
    Leg("ETH", D("8.000"), mark=D("105.00"), remaining_r=D("0.4")),
    Leg("SOL", D("5.000"), remaining_r=D("0.2")),
    Leg("BTC", D(1), side=SHORT, remaining_r=D(-1), inverse=True),
)
"""ETH risks 80, SOL 25 and the one-contract COIN-M short 5 (100 x 5 / 100), which hedges the
1 BTC pool to a coin delta of 0 (no COLLATERAL row): 110 USD in a cluster capped at 101 (0.01 x
10,100). Per unit of contribution the short (-1 / 5) would be the worst."""


def test_auto_reduce_skips_a_linked_coin_m_leg_and_gets_under_the_cap() -> None:
    legs = COIN_M_HEDGE
    marks = {leg.instrument: leg.mark for leg in legs}
    metrics = book_of(legs, coin_wallet=D(1))
    assert not metrics.collateral_coins()
    bindings = [bound(metrics, leg, legs, auto_reduce=True) for leg in legs]
    assert [(b.used, b.cap, b.excess) for b in bindings] == [(D(110), D(101), D(9))] * 3
    assert all(binding.linked == (legs[2].key,) for binding in bindings)
    assert [member.key for member in bindings[0].members] == [legs[0].key, legs[1].key]
    assert bindings[0].reducible == D(105)
    assert [binding.cluster_reduce for binding in bindings] == [D("0.1125"), None, None]
    decisions = [
        decide(binding, leg, auto_reduce=True) for binding, leg in zip(bindings, legs, strict=True)
    ]
    assert [decision.cover_quantity for decision in decisions] == [D("7.100"), D("5.000"), D(1)]
    assert decisions[2].review_requested is ExitCategory.PORTFOLIO_RISK
    assert not decisions[2].action_set() & {ManageAction.REDUCE, ManageAction.CLOSE}
    left = after(legs, decisions)
    resized = book_of([replace(leg, stop=None) for leg in left], coin_wallet=D(1), marks=marks)
    assert resized.clusters["AVAX"] == D(101)  # 71 + 25 + 5: at the cap, by sizes alone
    # Closing the short instead would leave the pool's 1 BTC unhedged: 100 x 0.30 = 30 USD.
    unhedged = book_of(legs[:2], coin_wallet=D(1), marks=marks)
    assert unhedged.clusters["AVAX"] == D(135)


def test_a_reduction_the_members_cannot_cover_is_withheld() -> None:
    """A resting SOL long of 30 units (150 USD of risk) and an ETH position at +1R risking 10: 160
    USD against the cap of 100. Closing ETH would still leave 150, so nobody gets a share."""
    entry = make_working_entry(
        symbol="SOLUSDT", quantity=D("30.000"), price=ENTRY, stop_price=D("95.00")
    )
    leg = Leg("ETH", D("1.000"), mark=D("105.00"))
    binding = bound(book_of((leg,), (entry,)), leg, (leg,), auto_reduce=True)
    assert (binding.used, binding.excess, binding.reducible) == (D(160), D(60), D(10))
    assert binding.withheld is ReduceWithheld.NOT_COVERABLE
    assert binding.cluster_reduce is None
    decision = decide(binding, leg, auto_reduce=True)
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
    unknown = bind(None, ETH_AT_1R, legs)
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
    unknown = bind(book_of(legs), asked, legs)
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
    unknown = bind(bybit, ETH_AT_1R, legs)
    assert unknown == ClusterUnknown(ClusterUnknownReason.POSITION_NOT_IN_BOOK)


def test_metrics_without_the_cluster_sum_give_no_fact() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    metrics = book_of(legs)
    only_gold = replace(metrics, clusters={"XAU": D(1)})
    unknown = bind(only_gold, ETH_AT_1R, legs)
    assert unknown == ClusterUnknown(ClusterUnknownReason.CLUSTER_NOT_IN_BOOK)


def test_the_inputs_are_checked() -> None:
    legs = (ETH_AT_1R, SOL_FLAT)
    metrics = book_of(legs)
    with pytest.raises(TypeError, match="auto_reduce is a bool"):
        bind_cluster(
            metrics,
            LIMITS,
            instrument=ETH_AT_1R.instrument,
            side=LONG,
            remaining_r={},
            auto_reduce=1,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="LONG or SHORT"):
        member_key(ETH_AT_1R.instrument, PositionDirection.FLAT)
    with pytest.raises(TypeError, match="InstrumentKey"):
        member_key("USD_M:ETHUSDT", LONG)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="ClusterUnknownReason"):
        ClusterUnknown("BOOK_UNAVAILABLE")  # type: ignore[arg-type]


# --- PP-9 ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Book:
    """A PP-9 book: its legs, the one more correlated long, ``auto_reduce``, the BTC shock, its
    working entries and its BTC pool (``None``: no COIN-M segment)."""

    legs: tuple[Leg, ...]
    extra: Leg
    auto_reduce: bool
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
        remaining_r=D(draw(st.integers(-30, 30))) / 10,
        inverse=inverse,
    )


@st.composite
def books(draw: st.DrawFn, *, hedge: bool = False) -> Book:
    """Two to five linear positions on distinct coins (the crypto cluster and gold), one more long
    on a free crypto coin (the added correlated exposure), ``auto_reduce`` and the BTC shock; and
    maybe a COIN-M BTCUSD_PERP leg on a BTC pool (often a short hedging it to within 0 to 2 BTC,
    else up to 40 BTC of collateral), and a working entry on a coin no leg holds. With the pool,
    BTCUSDT is neither held nor the extra long, so the BTC index is the one the COIN-M leg's mark
    gives, before and after. ``hedge``: always that COIN-M short hedging its pool to within 0 to
    2 BTC, with ``auto_reduce`` (the books where reducing it would raise the cluster's use)."""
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
        auto_reduce=hedge or draw(st.booleans()),
        shock=draw(st.booleans()),
        entries=entries,
        coin_wallet=wallet,
    )


def _decisions(
    legs: Sequence[Leg], metrics: BookMetrics, *, auto_reduce: bool, shock: bool
) -> tuple[list[ClusterBinding], list[ManageDecision]]:
    bindings = [bound(metrics, leg, legs, auto_reduce=auto_reduce) for leg in legs]
    decisions = [
        decide(binding, leg, auto_reduce=auto_reduce, shock=shock)
        for binding, leg in zip(bindings, legs, strict=True)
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
    legs, auto_reduce = book.legs, book.auto_reduce
    inputs = book.inputs(legs)
    metrics = metrics_of(inputs)
    bindings, decisions = _decisions(legs, metrics, auto_reduce=auto_reduce, shock=book.shock)
    for leg, decision in zip(legs, decisions, strict=True):
        _assert_no_entry(leg, decision)
    left = after(legs, decisions)
    inputs_after = book.inputs(left)
    metrics_after = metrics_of(inputs_after)
    assert metrics_after.equity == metrics.equity
    for coin in COINS:
        _assert_limits_held(cap_rows(inputs, coin), cap_rows(inputs_after, coin))
    assert metrics_after.long_side <= metrics.long_side
    assert metrics_after.short_side <= metrics.short_side
    cap = cluster_cap(metrics, LIMITS)
    for leg, binding in zip(legs, bindings, strict=True):
        used_after = metrics_after.clusters.get(binding.cluster, D(0))
        assert used_after <= binding.used
        if leg.inverse:
            assert binding.linked == (leg.key,)
            assert binding.cluster_reduce is None
        if not binding.cluster_cap_drift:
            assert binding.withheld is None
        elif binding.withheld is ReduceWithheld.NOT_COVERABLE:
            assert binding.reducible < binding.excess
            assert binding.cluster_reduce is None
        elif auto_reduce:
            assert binding.withheld is None
            assert used_after <= cap, binding.cluster
        else:
            assert binding.cluster_reduce is None


@given(books())
def test_pp9_more_correlated_exposure_never_loosens_a_decision(book: Book) -> None:
    legs, extra, auto_reduce, shock = book.legs, book.extra, book.auto_reduce, book.shock
    metrics = metrics_of(book.inputs(legs))
    bindings, decisions = _decisions(legs, metrics, auto_reduce=auto_reduce, shock=shock)
    more = (*legs, extra)
    metrics_more = metrics_of(book.inputs(more))
    for leg, binding, decision in zip(legs, bindings, decisions, strict=True):
        binding_more = bound(metrics_more, leg, more, auto_reduce=auto_reduce)
        if binding.cluster != TERMS.cluster_of(extra.coin):
            assert binding_more == binding
            continue
        assert binding_more.cluster_longs == binding.cluster_longs + 1
        assert binding_more.used > binding.used
        assert binding_more.cluster_cap_drift >= binding.cluster_cap_drift
        assert (binding_more.cluster_reduce or D(0)) >= (binding.cluster_reduce or D(0))
        decision_more = decide(binding_more, leg, auto_reduce=auto_reduce, shock=shock)
        _assert_no_entry(leg, decision_more)
        assert decision_more.cover_quantity <= decision.cover_quantity
        assert side_sign(leg.side) * (decision_more.stop_after - decision.stop_after) >= 0
        if decision.review_requested is not None:
            assert decision_more.review_requested is decision.review_requested


def test_risk_wire_codes_and_entry_action_boundary_are_explicit() -> None:
    correlation: str = "RISK.LIMIT_CORRELATION"
    unavailable: str = "RISK.STATS_UNAVAILABLE"
    assert RiskCode.LIMIT_CORRELATION == correlation
    assert RiskCode.STATS_UNAVAILABLE == unavailable
    assert frozenset({"ENTER_LONG", "ENTER_SHORT", "ADD"}) == ENTRY_ACTIONS
