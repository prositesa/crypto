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
* PP-9: after the decisions built from the derived facts are applied to the book and P4 computes
  it again, no cap of ``cap_headroom`` uses more than before (so every limit that held holds), and
  with ``auto_reduce`` every cluster is within its cap; metamorphic: one more correlated long
  never loosens a decision (no entry, a stop at least as tight, a cover at most as large). The
  signed net cap is stated by its two sides: closing one leg of a hedge can raise ``|net|`` by
  P4's own definition, and no exit raises the long side or the short side.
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
from tests.unit.risk.input_support import make_account, make_pool, make_working_entry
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
from trader_domain.risk_inputs import RiskInputs, WorkingEntry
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


@dataclass(frozen=True, slots=True)
class Leg:
    """One open position: a coin, a quantity, its mark, its side, its remaining R and its stop
    (``None``: the entry stop, 5 on the loss side of 100); ``stop_known`` False: the book knows
    no stop for it."""

    coin: str
    quantity: Decimal
    mark: Decimal = ENTRY
    side: PositionDirection = LONG
    remaining_r: Decimal = ZERO
    stop: Decimal | None = None
    stop_known: bool = True

    @property
    def entry_stop(self) -> Decimal:
        return ENTRY - side_sign(self.side) * RISK_DISTANCE

    @property
    def stop_in_force(self) -> Decimal:
        return self.entry_stop if self.stop is None else self.stop

    @property
    def instrument(self) -> InstrumentKey:
        return SPECS[self.coin].key

    @property
    def key(self) -> str:
        return member_key(self.instrument, self.side)


def inputs_of(legs: Sequence[Leg], entries: Sequence[WorkingEntry] = ()) -> RiskInputs:
    """The P4 inputs of a book holding ``legs`` (every coin listed and priced; a held coin at its
    leg's mark) and the working entries ``entries``."""
    positions = tuple(
        held(
            SPECS[leg.coin],
            direction=leg.side,
            quantity=leg.quantity,
            entry_price=ENTRY,
            isolated_wallet=leg.quantity * MARGIN_PER_UNIT,
            stop_price=leg.stop_in_force if leg.stop_known else None,
        )
        for leg in legs
    )
    account = make_account(
        pools=(make_pool(),), positions=positions, working_entries=tuple(entries)
    )
    prices = {leg.instrument: leg.mark for leg in legs}
    return book_inputs(list(SPECS.values()), accounts=(account,), prices=prices)


def metrics_of(inputs: RiskInputs, terms: BookTerms = TERMS) -> BookMetrics:
    """The real P4 metrics of the Binance scope."""
    equity = equity_for_sizing(inputs, BINANCE, terms)
    return book_metrics(scope=BINANCE, equity=equity, exposures=book_exposures(inputs, terms))


def book_of(legs: Sequence[Leg], entries: Sequence[WorkingEntry] = ()) -> BookMetrics:
    return metrics_of(inputs_of(legs, entries))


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
        assert binding.cluster_reduce is None
        decision = decide(binding, leg, auto_reduce=True)
        assert ManageAction.REDUCE not in decision.action_set()
        assert decision.review_requested is ExitCategory.PORTFOLIO_RISK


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

type Book = tuple[tuple[Leg, ...], Leg, bool, bool]


@st.composite
def _leg(draw: st.DrawFn, coin: str, *, side: PositionDirection | None = None) -> Leg:
    """A leg of 0.5 to 20 units whose mark lies 0.20 to 20.00 on the profit side of its stop."""
    chosen = side or draw(st.sampled_from([LONG, LONG, LONG, SHORT]))
    sign = side_sign(chosen)
    stop = ENTRY - sign * RISK_DISTANCE
    return Leg(
        coin,
        D(draw(st.integers(500, 20_000))) / 1000,
        mark=stop + sign * D(draw(st.integers(20, 2_000))) / 100,
        side=chosen,
        remaining_r=D(draw(st.integers(-30, 30))) / 10,
    )


@st.composite
def books(draw: st.DrawFn) -> Book:
    """Two to five positions on distinct coins (the crypto cluster and gold), one more long on a
    free crypto coin (the added correlated exposure), ``auto_reduce`` and the BTC shock."""
    crypto = draw(st.permutations(CRYPTO))
    coins = draw(st.permutations((*crypto[1:], "XAU")))[: draw(st.integers(2, 5))]
    legs = tuple(draw(_leg(coin)) for coin in coins)
    return legs, draw(_leg(crypto[0], side=LONG)), draw(st.booleans()), draw(st.booleans())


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


@given(books())
def test_pp9_every_p4_limit_holds_after_the_decisions(book: Book) -> None:
    legs, _, auto_reduce, shock = book
    inputs = inputs_of(legs)
    metrics = metrics_of(inputs)
    bindings, decisions = _decisions(legs, metrics, auto_reduce=auto_reduce, shock=shock)
    for leg, decision in zip(legs, decisions, strict=True):
        _assert_no_entry(leg, decision)
    left = after(legs, decisions)
    inputs_after = inputs_of(left)
    metrics_after = metrics_of(inputs_after)
    assert metrics_after.equity == metrics.equity
    for coin in COINS:
        before_rows = cap_rows(inputs, coin)
        after_rows = cap_rows(inputs_after, coin)
        assert [row.key for row in after_rows] == [row.key for row in before_rows]
        for before, now in zip(before_rows, after_rows, strict=True):
            assert now.limit == before.limit
            if before.key == NET_KEY:
                continue
            assert now.used <= before.used, before.key
            if before.used <= before.limit:
                assert now.used <= now.limit, before.key
            if before.max_quantity is not None and now.max_quantity is not None:
                assert now.max_quantity >= before.max_quantity, before.key
    assert metrics_after.long_side <= metrics.long_side
    assert metrics_after.short_side <= metrics.short_side
    cap = cluster_cap(metrics, LIMITS)
    for binding in bindings:
        used_after = metrics_after.clusters.get(binding.cluster, D(0))
        assert used_after <= binding.used
        if auto_reduce:
            assert used_after <= cap, binding.cluster
        elif binding.cluster_cap_drift:
            assert binding.cluster_reduce is None


@given(books())
def test_pp9_more_correlated_exposure_never_loosens_a_decision(book: Book) -> None:
    legs, extra, auto_reduce, shock = book
    metrics = book_of(legs)
    bindings, decisions = _decisions(legs, metrics, auto_reduce=auto_reduce, shock=shock)
    more = (*legs, extra)
    metrics_more = book_of(more)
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
