"""OP15/OP16: one ``ManageFacts`` assembled from an explicit observation and the two P4 bindings
(``manage_facts``), and the recompute of the liquidation facts after funding (M10-43).

The position is the long of ``support`` (entry 100.00, stop 98.00, 10 units, tick 0.01) on
``BTCUSDT`` (USD-M), or its mirror short (stop 102.00), with the margin inputs of
``test_liquidation_binding`` (its SYNTHETIC one-tier-then-two USD-M table, B = 3, so the buffer is
6.00) and a real P4 book of ``test_cluster_binding`` (cluster cap 100 USD; the five crypto coins
are one cluster). The book's own isolated wallets are those of its builders, independent of the
margin inputs (both SYNTHETIC: each binding reads only its own input). Expected prices are those
written out by hand in ``test_liquidation_binding``:

* long, wallet 100: 90.91; wallet 89 (a payment of 11): 92.03, 5.97 beyond the stop, restored to
  98.03 at the mark 100.00 and closed at the mark 98.30 (98.03 is inside the gap floor there);
* short, wallet 100: 108.91.

Controls, each with the mutant that turns it RED (lesson 81): the funding golden without the
recompute (M10-43), the long golden with the cluster binding dropped and with the liquidation
facts dropped, the unknown goldens on a fail-open assembler that lets ``liquidation=None`` (or the
placeholder cluster fields) stand in for missing data, the margin refusal on an assembler that
gives facts without liquidation to a margin that is not ``MarginInputs`` (the removed "cash" path:
every ``ContractVenue`` segment is a derivatives segment), and the end-to-end FUNDING event through
the real ``PositionManager.handle`` without the recompute.
"""

import asyncio
from collections.abc import Callable
from dataclasses import fields, replace
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.unit.position.support import (
    ENTRY,
    FILL_NS,
    HOUR_NS,
    QUANTITY,
    STOP,
    funding,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
    reading,
)
from tests.unit.position.test_cluster_binding import Leg, book_of, ranks
from tests.unit.position.test_liquidation_binding import BUFFER, SHORT_STOP, TABLE
from tests.unit.position.test_liquidation_binding import _inputs as margin_of
from tests.unit.position.test_manager_runtime import _runtime, _trade
from tests.unit.risk.book_support import LIMITS
from tests.unit.risk.support import TRADE_ID
from trader.positions.manager import EventKind, ExecutionAvailability, ManagementEvent
from trader_domain import manage_facts
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_cluster import (
    ClusterBinding,
    ClusterUnknown,
    ClusterUnknownReason,
    bind_cluster,
    member_key,
)
from trader_domain.manage_eval import decide_manage
from trader_domain.manage_facts import (
    CLUSTER_REASON,
    LIQUIDATION_REASON,
    BookInputs,
    FactsUnknown,
    FactsUnknownReason,
    FundingAssembly,
    MarketObservation,
    assemble_facts,
    funding_recomputed,
)
from trader_domain.manage_liquidation import (
    FundingRecompute,
    MarginInputs,
    after_funding,
    liquidation_reading,
    with_liquidation,
)
from trader_domain.manage_vocab import (
    EvidenceKind,
    ExitProfile,
    LiquidationFacts,
    ManageAction,
    ManageFacts,
    ManageReason,
    Truth,
)
from trader_domain.risk_book import BookMetrics
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venues import InstrumentKey

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
NOW: Final = FILL_NS + HOUR_NS
BTC_LONG: Final = Leg("BTC", QUANTITY, stop=STOP)
"""The position in the book: risk 10 x 2.00 = 20 USD."""
BTC_SHORT: Final = Leg("BTC", QUANTITY, side=SHORT, stop=SHORT_STOP)
ETH_AT_1R: Final = Leg("ETH", D("2.000"), mark=D("105.00"))
"""A second long of the cluster: risk 2 x 10.00 = 20 USD."""
INSTRUMENT: Final = BTC_LONG.instrument
FAR_FUNDING: Final = funding("0.0001", at_ns=NOW + 3 * HOUR_NS, following_ns=NOW + 11 * HOUR_NS)
"""A funding time far outside the PM-6 lead window: funding itself closes nothing here."""

Assemble = Callable[..., ManageFacts | FactsUnknown]


def observation(**changes: Any) -> MarketObservation:
    """The quiet evaluation of ``support.make_facts``: mark 100, ATR 1.5, spread 1 bp, cost 12
    bps, no funding, no session, no shock, no working entry."""
    base = MarketObservation(
        now_ns=NOW,
        mark=ENTRY,
        atr=D("1.5"),
        spread=D("0.0001"),
        cost_rt=D("0.0012"),
        bar_closed=True,
        invalidation=(),
        funding=None,
        session_close_ns=None,
        session_close_weekend=False,
        btc_shock_down=False,
        entry_working=False,
    )
    return replace(base, **changes)


def book(
    metrics: BookMetrics | None, legs: tuple[Leg, ...] = (), *, auto_reduce: bool = False
) -> BookInputs:
    return BookInputs(
        metrics=metrics, limits=LIMITS, remaining_r=ranks(legs), auto_reduce=auto_reduce
    )


def book_with(*legs: Leg, auto_reduce: bool = False) -> BookInputs:
    return book(book_of(legs), legs, auto_reduce=auto_reduce)


def assemble(
    *,
    side: PositionDirection = LONG,
    margin: MarginInputs | None = None,
    inputs: BookInputs | None = None,
    seen: MarketObservation | None = None,
    subject: Assemble = assemble_facts,
) -> ManageFacts | FactsUnknown:
    """``subject`` for the standard position of ``side`` (wallet 100, the book holding it)."""
    leg = BTC_LONG if side is LONG else BTC_SHORT
    return subject(
        seen or observation(),
        instrument=INSTRUMENT,
        side=side,
        margin=margin_of(side) if margin is None else margin,
        book=book_with(leg) if inputs is None else inputs,
    )


def _facts(result: ManageFacts | FactsUnknown) -> ManageFacts:
    assert isinstance(result, ManageFacts), result
    return result


def _unknown(result: ManageFacts | FactsUnknown) -> FactsUnknown:
    assert isinstance(result, FactsUnknown), result
    return result


def _profile(side: PositionDirection) -> ExitProfile:
    return make_profile() if side is LONG else make_short()


# --- goldens: every field from its own input -----------------------------------------------------


def _golden_long_with_two_cluster_longs() -> None:
    facts = _facts(assemble(inputs=book_with(BTC_LONG, ETH_AT_1R)))
    assert facts == make_facts(
        cluster_longs=2,
        cluster_cap_drift=False,
        cluster_reduce=None,
        liquidation=LiquidationFacts(price=D("90.91"), buffer=BUFFER),
    )


def test_the_long_carries_phase_4s_price_and_the_books_cluster_facts() -> None:
    _golden_long_with_two_cluster_longs()


def test_mutant_dropped_cluster_binding_turns_the_long_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ClusterBinding, "manage_facts", lambda _self, base: base)
    with pytest.raises(AssertionError):
        _golden_long_with_two_cluster_longs()


def test_mutant_dropped_liquidation_facts_turns_the_long_golden_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(manage_facts, "with_liquidation", lambda facts, _reading: facts)
    with pytest.raises(AssertionError):
        _golden_long_with_two_cluster_longs()


def test_the_short_carries_its_own_price_and_no_cluster_long() -> None:
    facts = _facts(assemble(side=SHORT))
    assert facts == make_facts(
        cluster_longs=0, liquidation=LiquidationFacts(price=D("108.91"), buffer=BUFFER)
    )


def test_every_market_field_is_the_observations() -> None:
    """Each observed field reaches the facts unchanged (each value differs from the default)."""
    seen = observation(
        now_ns=NOW + 7,
        mark=D("101.23"),
        atr=D("2.5"),
        spread=D("0.0003"),
        cost_rt=D("0.002"),
        bar_closed=False,
        invalidation=(reading(Truth.TRUE, EvidenceKind.SAMPLE),),
        funding=FAR_FUNDING,
        session_close_ns=NOW + HOUR_NS,
        session_close_weekend=True,
        btc_shock_down=True,
        entry_working=True,
    )
    facts = _facts(assemble(seen=seen))
    for field in fields(MarketObservation):
        assert getattr(facts, field.name) == getattr(seen, field.name), field.name


def test_a_cap_drift_with_auto_reduce_gives_this_positions_share() -> None:
    """BTC 20 + ETH 80 + SOL 10 = 110 USD against the cap 100: an excess of 10. BTC's remaining
    R per unit of contribution (-0.5 / 20) is the worst, so it takes the whole excess: 10 / 20."""
    legs = (
        replace(BTC_LONG, remaining_r=D("-0.5")),
        Leg("ETH", D("8.000"), mark=D("105.00"), remaining_r=D("0.4")),
        Leg("SOL", D("2.000"), remaining_r=D("0.2")),
    )
    inputs = book_with(*legs, auto_reduce=True)
    facts = _facts(assemble(inputs=inputs))
    assert (facts.cluster_longs, facts.cluster_cap_drift, facts.cluster_reduce) == (
        3,
        True,
        D("0.5"),
    )
    binding = bind_cluster(
        inputs.metrics,
        LIMITS,
        instrument=INSTRUMENT,
        side=LONG,
        remaining_r=ranks(legs),
        auto_reduce=True,
    )
    assert isinstance(binding, ClusterBinding)
    assert facts == with_liquidation(
        binding.manage_facts(make_facts()), liquidation_reading(margin_of())
    )
    without = _facts(assemble(inputs=book_with(*legs)))
    assert (without.cluster_cap_drift, without.cluster_reduce) == (True, None)


# --- every position has a venue liquidation: no margin other than MarginInputs ----------------

DERIVATIVES_SEGMENTS: Final = frozenset(
    {"USD_M", "COIN_M", "BYBIT_LINEAR", "OKX_SWAP", "KRAKEN_PF"}
)
"""The futures/perpetual listing segments (contract_family.ContractVenue): each has a venue
liquidation, so no position named by an ``InstrumentKey`` is without one."""

NOT_MARGIN: Final = [None, "CASH", D(100)]
"""Margins that are not ``MarginInputs``: nothing, the removed cash marker, a bare wallet."""


def _only_derivatives(segments: frozenset[str]) -> None:
    assert segments == DERIVATIVES_SEGMENTS


def test_every_segment_an_instrument_can_name_is_a_derivatives_segment() -> None:
    _only_derivatives(frozenset(segment.value for segment in ContractVenue))
    assert INSTRUMENT.segment is ContractVenue.USD_M
    assert not hasattr(manage_facts, "NoMargin")


def test_mutant_a_spot_segment_turns_the_derivatives_pin_red() -> None:
    with pytest.raises(AssertionError):
        _only_derivatives(frozenset(segment.value for segment in ContractVenue) | {"SPOT"})


def _cash_open(
    seen: MarketObservation,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    margin: object,
    book: BookInputs,
) -> ManageFacts | FactsUnknown:
    """The mutant: the removed ``NoMargin`` path, where a margin that is not ``MarginInputs``
    gives the cluster facts with ``liquidation=None`` for a futures position."""
    if isinstance(margin, MarginInputs):
        return assemble_facts(seen, instrument=instrument, side=side, margin=margin, book=book)
    cluster = bind_cluster(
        book.metrics,
        book.limits,
        instrument=instrument,
        side=side,
        remaining_r=book.remaining_r,
        auto_reduce=book.auto_reduce,
    )
    assert isinstance(cluster, ClusterBinding)
    return cluster.manage_facts(manage_facts._base(seen))


def _golden_margin_refusal(subject: Assemble, margin: object) -> None:
    valid = subject(
        observation(),
        instrument=INSTRUMENT,
        side=LONG,
        margin=margin_of(),
        book=book_with(BTC_LONG, ETH_AT_1R),
    )
    assert isinstance(valid, ManageFacts)  # the valid request, before the single change
    assert valid.liquidation is not None
    with pytest.raises(TypeError, match="its margin is MarginInputs"):
        subject(
            observation(),
            instrument=INSTRUMENT,
            side=LONG,
            margin=margin,
            book=book_with(BTC_LONG, ETH_AT_1R),
        )


@pytest.mark.parametrize("margin", NOT_MARGIN)
def test_a_futures_position_without_margin_inputs_is_refused(margin: object) -> None:
    _golden_margin_refusal(assemble_facts, margin)


@pytest.mark.parametrize("margin", NOT_MARGIN)
def test_mutant_facts_without_liquidation_turn_the_margin_refusal_red(margin: object) -> None:
    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        _golden_margin_refusal(_cash_open, margin)


# --- unknowns: no facts stand in for missing data ----------------------------------------------

ONE_TIER: Final = TABLE.model_copy(update={"tiers": TABLE.tiers[:1]})

UNKNOWN_ROWS: Final = [
    # a wallet of the whole notional: a 1x long is never liquidated
    (LONG, {"wallet": "1000"}, None, (FactsUnknownReason.LIQUIDATION_NONE,)),
    # a short whose wallet has lost the whole notional: under maintenance at every price
    (SHORT, {"wallet": "-1000"}, None, (FactsUnknownReason.LIQUIDATION_IMMEDIATE,)),
    # 600 units are 60 000, at the cap of a one-tier table: no tier
    (
        LONG,
        {"wallet": "6000", "quantity": D("600.000"), "table": ONE_TIER},
        None,
        (FactsUnknownReason.LIQUIDATION_CALC_FAILURE,),
    ),
    (LONG, {}, "no book", (FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE,)),
    (LONG, {}, "no position", (FactsUnknownReason.CLUSTER_POSITION_NOT_IN_BOOK,)),
    (LONG, {}, "no cluster", (FactsUnknownReason.CLUSTER_NOT_IN_BOOK,)),
    (
        LONG,
        {"wallet": "1000"},
        "no book",
        (FactsUnknownReason.LIQUIDATION_NONE, FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE),
    ),
]


def _book_case(case: str | None, side: PositionDirection) -> BookInputs:
    leg = BTC_LONG if side is LONG else BTC_SHORT
    if case is None:
        return book_with(leg)
    if case == "no book":
        return book(None, (leg,))
    if case == "no position":
        return book_with(ETH_AT_1R)
    assert case == "no cluster"
    metrics = book_of((leg,))
    return book(replace(metrics, clusters={"XAU": D(1)}), (leg,))


def _golden_unknown(
    subject: Assemble,
    side: PositionDirection,
    margin: dict[str, Any],
    case: str | None,
    reasons: tuple[FactsUnknownReason, ...],
) -> None:
    inputs = margin_of(side, **margin)
    result = _unknown(
        assemble(side=side, margin=inputs, inputs=_book_case(case, side), subject=subject)
    )
    assert result.reasons == reasons
    assert result.liquidation == liquidation_reading(inputs)
    assert result.immediate is (FactsUnknownReason.LIQUIDATION_IMMEDIATE in reasons)
    if any(reason in CLUSTER_REASON.values() for reason in reasons):
        assert isinstance(result.cluster, ClusterUnknown)
    else:
        assert isinstance(result.cluster, ClusterBinding)


def _fail_open(
    seen: MarketObservation,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    margin: MarginInputs,
    book: BookInputs,
) -> ManageFacts | FactsUnknown:
    """The mutant: a missing reading or cluster leaves the placeholder fields (``liquidation``
    None, no cluster long) standing in for what is not known."""
    facts = make_facts(**{field.name: getattr(seen, field.name) for field in fields(seen)})
    facts = replace(facts, cluster_longs=0)
    cluster = bind_cluster(
        book.metrics,
        book.limits,
        instrument=instrument,
        side=side,
        remaining_r=book.remaining_r,
        auto_reduce=book.auto_reduce,
    )
    if isinstance(cluster, ClusterBinding):
        facts = cluster.manage_facts(facts)
    return with_liquidation(facts, liquidation_reading(margin))


@pytest.mark.parametrize(("side", "margin", "case", "reasons"), UNKNOWN_ROWS)
def test_what_is_not_known_is_an_explicit_unknown(
    side: PositionDirection,
    margin: dict[str, Any],
    case: str | None,
    reasons: tuple[FactsUnknownReason, ...],
) -> None:
    _golden_unknown(assemble_facts, side, margin, case, reasons)


@pytest.mark.parametrize(("side", "margin", "case", "reasons"), UNKNOWN_ROWS)
def test_mutant_fail_open_assembly_turns_the_unknown_goldens_red(
    side: PositionDirection,
    margin: dict[str, Any],
    case: str | None,
    reasons: tuple[FactsUnknownReason, ...],
) -> None:
    with pytest.raises(AssertionError):
        _golden_unknown(_fail_open, side, margin, case, reasons)


def test_the_reason_tables_cover_every_status_and_cluster_reason_once() -> None:
    assert set(LIQUIDATION_REASON) == set(LiquidationStatus) - {LiquidationStatus.PRICE}
    assert set(CLUSTER_REASON) == set(ClusterUnknownReason)
    values = [*LIQUIDATION_REASON.values(), *CLUSTER_REASON.values()]
    assert sorted(values) == sorted(FactsUnknownReason)


def test_an_unknown_without_a_cluster_problem_still_carries_the_binding() -> None:
    result = _unknown(assemble(margin=margin_of(wallet="1000")))
    assert isinstance(result.cluster, ClusterBinding)
    assert result.cluster.cluster_longs == 1
    no_book = _unknown(assemble(inputs=book(None, (BTC_LONG,))))
    assert no_book.reasons == (FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE,)
    assert no_book.liquidation == liquidation_reading(margin_of())
    assert no_book.liquidation.facts is not None  # the reading was made; only the book is missing
    assert not no_book.immediate


# --- the recompute after funding (M10-43) ------------------------------------------------------


def _stale(inputs: MarginInputs, *, wallet_delta: Decimal) -> FundingRecompute:
    """The M10-43 mutant: the wallet is settled but the reading of before the settlement stays."""
    return FundingRecompute(
        inputs=after_funding(inputs, wallet_delta=wallet_delta),
        reading=liquidation_reading(inputs),
    )


FUNDING_ROWS: Final = [
    (LONG, "100.00", ManageAction.TIGHTEN_STOP, D("98.03")),
    (LONG, "98.30", ManageAction.CLOSE, D("10.000")),
]


def _golden_funding(mark: str, action: ManageAction, level: Decimal) -> None:
    """Before the payment PM-1 holds; after a payment of 11 the assembled facts carry 92.03 and
    the decision at ``mark`` is ``action`` at ``level``."""
    profile = make_profile()
    seen = observation(mark=D(mark), funding=FAR_FUNDING)
    before = _facts(assemble(seen=seen))
    assert decide_manage(profile, make_state(profile), before, make_filters()).is_hold
    settled = funding_recomputed(
        seen,
        instrument=INSTRUMENT,
        side=LONG,
        margin=margin_of(),
        wallet_delta=D(-11),
        book=book_with(BTC_LONG),
    )
    assert settled.inputs == margin_of(wallet="89")
    facts = _facts(settled.facts)
    assert facts.liquidation == LiquidationFacts(price=D("92.03"), buffer=BUFFER)
    assert facts == replace(before, liquidation=facts.liquidation)
    decision = decide_manage(profile, make_state(profile), facts, make_filters())
    assert len(decision.steps) == 1, decision.steps
    step = decision.steps[0]
    assert (step.action, step.reason) == (action, ManageReason.LIQUIDATION_BUFFER)
    assert (step.stop if step.stop is not None else step.quantity) == level


@pytest.mark.parametrize(("side", "mark", "action", "level"), FUNDING_ROWS)
def test_a_funding_payment_recomputes_the_facts_and_tightens_or_closes(
    side: PositionDirection, mark: str, action: ManageAction, level: Decimal
) -> None:
    del side
    _golden_funding(mark, action, level)


@pytest.mark.parametrize(("side", "mark", "action", "level"), FUNDING_ROWS)
def test_mutant_m10_43_skipped_recompute_turns_the_funding_golden_red(
    monkeypatch: pytest.MonkeyPatch,
    side: PositionDirection,
    mark: str,
    action: ManageAction,
    level: Decimal,
) -> None:
    del side
    monkeypatch.setattr(manage_facts, "liquidation_after_funding", _stale)
    with pytest.raises(AssertionError):
        _golden_funding(mark, action, level)


def test_a_zero_settlement_assembles_what_assembly_does_and_keeps_the_inputs() -> None:
    settled = funding_recomputed(
        observation(),
        instrument=INSTRUMENT,
        side=LONG,
        margin=margin_of(),
        wallet_delta=D(0),
        book=book_with(BTC_LONG),
    )
    assert settled == FundingAssembly(inputs=margin_of(), facts=assemble())


def test_a_settlement_into_no_price_is_an_unknown_with_the_settled_inputs() -> None:
    """A long whose wallet reaches the whole notional after a funding credit is never liquidated:
    the result is the unknown, and the settled wallet is still the one in force."""
    settled = funding_recomputed(
        observation(),
        instrument=INSTRUMENT,
        side=LONG,
        margin=margin_of(),
        wallet_delta=D(900),
        book=book_with(BTC_LONG),
    )
    assert settled.inputs.isolated_wallet == D(1000)
    assert _unknown(settled.facts).reasons == (FactsUnknownReason.LIQUIDATION_NONE,)


# --- end to end: a FUNDING event through the real PositionManager.handle ----------------------


def _funding_event(facts: ManageFacts) -> ManagementEvent:
    return ManagementEvent(
        trade_ref=TRADE_ID,
        sequence=0,
        event_ref="funding:0",
        kind=EventKind.FUNDING,
        expected_state_ver=0,
        facts=facts,
        availability=ExecutionAvailability.ACTIVE,
    )


def _golden_manager_funding(mark: str, action: ManageAction, level: Decimal) -> None:
    """The assembled FUNDING event, handed to the real manager with the in-memory journal, risk
    and execution doubles of ``test_manager_runtime``, dispatches exactly ``action``; the same
    event before the payment dispatches nothing."""

    async def scenario() -> None:
        seen = observation(mark=D(mark), funding=FAR_FUNDING)
        manager, _, risk, execution, journal = _runtime()
        await manager.open(_trade())
        held = await manager.handle(_funding_event(_facts(assemble(seen=seen))))
        assert held.decision is not None
        assert held.decision.steps == ()
        assert not execution.calls
        assert not risk.calls

        manager, _, _, execution, journal = _runtime()
        await manager.open(_trade())
        settled = funding_recomputed(
            seen,
            instrument=INSTRUMENT,
            side=LONG,
            margin=margin_of(),
            wallet_delta=D(-11),
            book=book_with(BTC_LONG),
        )
        record = await manager.handle(_funding_event(_facts(settled.facts)))
        assert journal.rows[TRADE_ID] == record
        assert record.decision is not None
        assert [(s.action, s.reason) for s in record.decision.steps] == [
            (action, ManageReason.LIQUIDATION_BUFFER)
        ]
        assert len(execution.calls) == 1
        sent = execution.calls[0].step
        assert (sent.action, sent.reason) == (action, ManageReason.LIQUIDATION_BUFFER)
        assert (sent.stop if sent.stop is not None else sent.quantity) == level

    asyncio.run(scenario())


@pytest.mark.parametrize(("side", "mark", "action", "level"), FUNDING_ROWS)
def test_an_assembled_funding_event_tightens_or_closes_through_the_manager(
    side: PositionDirection, mark: str, action: ManageAction, level: Decimal
) -> None:
    del side
    _golden_manager_funding(mark, action, level)


@pytest.mark.parametrize(("side", "mark", "action", "level"), FUNDING_ROWS)
def test_mutant_m10_43_skipped_recompute_turns_the_manager_golden_red(
    monkeypatch: pytest.MonkeyPatch,
    side: PositionDirection,
    mark: str,
    action: ManageAction,
    level: Decimal,
) -> None:
    del side
    monkeypatch.setattr(manage_facts, "liquidation_after_funding", _stale)
    with pytest.raises(AssertionError):
        _golden_manager_funding(mark, action, level)


# --- refusals ----------------------------------------------------------------------------------


def test_the_margin_the_side_and_the_instrument_name_one_position() -> None:
    assert isinstance(assemble(), ManageFacts)  # the valid request, before each single change
    with pytest.raises(ValueError, match="the margin inputs belong to the other side"):
        assemble(side=LONG, margin=margin_of(SHORT))
    other = TABLE.model_copy(update={"symbol": "ETHUSDT"})
    with pytest.raises(ValueError, match="the bracket table belongs to another instrument"):
        assemble(margin=margin_of(table=other))
    with pytest.raises(TypeError, match="its margin is MarginInputs"):
        assemble_facts(
            observation(),
            instrument=INSTRUMENT,
            side=LONG,
            margin=None,  # type: ignore[arg-type]
            book=book_with(BTC_LONG),
        )
    with pytest.raises(ValueError, match="a position is LONG or SHORT"):
        assemble_facts(
            observation(),
            instrument=INSTRUMENT,
            side=PositionDirection.FLAT,
            margin=margin_of(),
            book=book_with(BTC_LONG),
        )
    with pytest.raises(TypeError, match="InstrumentKey"):
        assemble_facts(
            observation(),
            instrument=INSTRUMENT.text,  # type: ignore[arg-type]
            side=LONG,
            margin=margin_of(),
            book=book_with(BTC_LONG),
        )
    with pytest.raises(TypeError, match="the book inputs are BookInputs"):
        assemble(inputs=book_with(BTC_LONG).metrics)  # type: ignore[arg-type]


def test_a_funding_settlement_needs_an_isolated_wallet_and_a_finite_change() -> None:
    valid: dict[str, Any] = {
        "instrument": INSTRUMENT,
        "side": LONG,
        "margin": margin_of(),
        "wallet_delta": D(-1),
        "book": book_with(BTC_LONG),
    }
    assert isinstance(funding_recomputed(observation(), **valid), FundingAssembly)
    with pytest.raises(TypeError, match="moves the isolated wallet of MarginInputs"):
        funding_recomputed(observation(), **(valid | {"margin": None}))
    with pytest.raises(ValueError, match="the wallet change must be a finite Decimal"):
        funding_recomputed(observation(), **(valid | {"wallet_delta": D("NaN")}))


def test_book_inputs_and_unknowns_are_checked() -> None:
    inputs = book_with(BTC_LONG)
    assert inputs.remaining_r == {member_key(INSTRUMENT, LONG): D(0)}
    with pytest.raises(TypeError):
        inputs.remaining_r[member_key(INSTRUMENT, LONG)] = D(1)  # type: ignore[index]
    with pytest.raises(TypeError, match="auto_reduce is a bool"):
        replace(inputs, auto_reduce=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="P4 RiskLimitSet"):
        replace(inputs, limits=None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="P4 BookMetrics or None"):
        replace(inputs, metrics={})  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="a mapping by member key"):
        replace(inputs, remaining_r=())  # type: ignore[arg-type]
    binding = ClusterUnknown(ClusterUnknownReason.BOOK_UNAVAILABLE)
    made = liquidation_reading(margin_of())
    valid = FactsUnknown(
        reasons=(FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE,), liquidation=made, cluster=binding
    )
    assert valid.liquidation is made  # the valid unknown, before each single change
    with pytest.raises(TypeError, match="carries the LiquidationReading that was made"):
        replace(valid, liquidation=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at least one reason"):
        FactsUnknown(reasons=(), liquidation=made, cluster=binding)
    with pytest.raises(ValueError, match="unique and in FactsUnknownReason order"):
        FactsUnknown(
            reasons=(
                FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE,
                FactsUnknownReason.LIQUIDATION_NONE,
            ),
            liquidation=made,
            cluster=binding,
        )
    with pytest.raises(TypeError, match="a FactsUnknownReason"):
        FactsUnknown(
            reasons=("LIQUIDATION_NONE",),  # type: ignore[arg-type]
            liquidation=made,
            cluster=binding,
        )
    with pytest.raises(ValueError, match="the mark must be above zero"):
        assemble(seen=observation(mark=D(0)))
