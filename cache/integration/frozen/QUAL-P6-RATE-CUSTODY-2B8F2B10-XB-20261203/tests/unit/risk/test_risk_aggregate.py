"""The aggregate layer across venues, its pure rules (multi-venue plan task MV14, slice MV14a).

What is pinned here (.cache/mv-design/PLAN.md 4.4 and MV14; P4 AMENDMENT 5 and 7):

* rule MV-0: a venue whose snapshot is unreconciled, too old or from the future, or (on a LIVE
  book, the only book that reads the state) whose state is UNKNOWN, is STALE: it contributes 0 to
  ``E_agg`` while what it holds still counts in the one-bet rule; ``E_agg`` equals
  ``risk_book.equity_for_sizing`` over AGGREGATE when no venue is UNKNOWN (the two share one
  freshness rule); an entry on the stale venue itself gets no code from this layer (the venue
  layer refuses it, so a Binance-only verdict keeps its P4 codes); a Kraken USD pool fails closed
  until KR12 converts it;
* the golden of the plan at this layer: one UNKNOWN venue holding BTC (long or short) refuses BTC
  on every other venue and allows ETH; the venue itself is the venue layer's (composed in MV14b);
* the one-bet rule over positions, working entries and reservations of ANOTHER venue, whatever
  their side (no cross-venue hedge credit), never over the candidate's own venue, off only when
  the user's key says so;
* ``candidate_of`` gives a risk-reducing intent no candidate before it reads the coin map;
* the manual lock over every venue (UNDERLYING) or the one instrument (SYMBOL), never for his own
  MANUAL intents;
* his switch per venue; the FAST budget counted across venues at its exact boundaries;
* a risk-reducing intent is never refused, whatever the state;
* the NAV golden of the plan (600 falls to 570, a 200 USD venue is connected: NAV 19/20 and
  drawdown 1/20 unchanged), the removal of a venue and flow neutrality with Fraction oracles;
* the policy reads every aggregate key by its exact name and defaults none; the direction rows of
  the aggregate keys (the P4 R2 law) and the limit set that leaves the aggregate limit alone.

Module-scoped inputs are plain frozen data; nothing here evaluates a runtime.
"""

import ast
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.risk.book_support import book_inputs, coin_spec, held, make_terms
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_bybit_spec,
    make_okx_spec,
    make_pool,
)
from tests.unit.risk.support import LIMIT_VALUES, make_intent, make_limits
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_aggregate import (
    RULE_CODES,
    AggregateCandidate,
    AggregateError,
    AggregatePolicy,
    AggregateRefusal,
    AggregateRule,
    CoinHolding,
    FastBudget,
    FastUse,
    VenueLedgers,
    VenueStanding,
    activate_venue,
    aggregate_equity,
    aggregate_refusals,
    candidate_of,
    coin_holdings,
    refusal_codes,
    remove_venue,
    venue_flow,
    venue_standings,
)
from trader_domain.risk_book import (
    BookError,
    Exposure,
    ExposureKind,
    RiskScope,
    book_exposures,
    book_metrics,
    equity_for_sizing,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    AccountState,
    CoinMappingFacts,
    CoinMatch,
    RiskInputs,
    VenueActivationFacts,
    VenueStateName,
)
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook
from trader_domain.risk_limits import (
    AGGREGATE_DIRECTIONS,
    AGGREGATE_KEYS,
    AGGREGATE_LIMIT_KEYS,
    LIMIT_DIRECTIONS,
    LIMIT_KEYS,
    MANUAL_LOCK_SCOPE_KEY,
    ONE_VENUE_PER_UNDERLYING_KEY,
    LimitDirection,
    LimitSetStatus,
    LockScope,
    RiskLimitSet,
    aggregate_looser_keys,
    venue_switch_key,
)
from trader_domain.risk_state import NavLedger, StateError
from trader_domain.venues import InstrumentKey, VenueId, venue_of

D = Decimal
TERMS: Final = make_terms()
STATE_AGE_NS: Final = TERMS.max_account_age_ns
"""The age a venue's activation facts may have in these tests (an input of the composition)."""
BTC_PRICE: Final = D(100_000)
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
INCREASING: Final = IntentEffect.RISK_INCREASING
REDUCING: Final = IntentEffect.RISK_REDUCING

BINANCE_BTC: Final = coin_spec("BTC")
BINANCE_ETH: Final = coin_spec("ETH")
BYBIT_BTC: Final = make_bybit_spec()
BYBIT_ETH: Final = make_bybit_spec(symbol="ETHUSDT", base_asset="ETH")
OKX_BTC: Final = make_okx_spec()
OKX_ETH: Final = make_okx_spec(symbol="ETH-USDT-SWAP", base_asset="ETH")
SPECS: Final = (BINANCE_BTC, BINANCE_ETH, BYBIT_BTC, BYBIT_ETH, OKX_BTC, OKX_ETH)
PRICES: Final = {spec.key: (BTC_PRICE if spec.base_asset == "BTC" else D(100)) for spec in SPECS}

# The three venues' segments and instruments, by venue, for the candidates of the tests.
BTC_KEY: Final = {
    VenueId.BINANCE: BINANCE_BTC.key,
    VenueId.BYBIT: BYBIT_BTC.key,
    VenueId.OKX: OKX_BTC.key,
}
ETH_KEY: Final = {
    VenueId.BINANCE: BINANCE_ETH.key,
    VenueId.BYBIT: BYBIT_ETH.key,
    VenueId.OKX: OKX_ETH.key,
}
COIN_M_BTC: Final = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")


def policy(**overrides: Any) -> AggregatePolicy:
    """The plan's defaults: one bet per coin, the coin lock, every switch ON."""
    fields: dict[str, Any] = {
        "one_venue_per_underlying": True,
        "lock_scope": LockScope.UNDERLYING,
        "trading_enabled": dict.fromkeys(VenueId, True),
    }
    fields.update(overrides)
    return AggregatePolicy(**fields)


def budget(**overrides: Any) -> FastBudget:
    """At most 2 fast trades and a 2% daily fast loss of 20,000 USD (400 USD), nothing used."""
    fields: dict[str, Any] = {
        "max_trades": 2,
        "daily_loss_fraction": D("0.02"),
        "day_start_equity_usd": D(20_000),
        "uses": (),
    }
    fields.update(overrides)
    return FastBudget(**fields)


def fresh_standings() -> tuple[VenueStanding, ...]:
    return tuple(VenueStanding(venue=venue, fresh=True, equity=D(1_000)) for venue in VenueId)


def candidate(key: InstrumentKey, coin: str, **overrides: Any) -> AggregateCandidate:
    fields: dict[str, Any] = {
        "key": key,
        "coin": coin,
        "origin": IntentOrigin.AI,
        "effect": INCREASING,
        "fast": False,
    }
    fields.update(overrides)
    return AggregateCandidate(**fields)


def refusals(cand: AggregateCandidate, **overrides: Any) -> tuple[AggregateRefusal, ...]:
    fields: dict[str, Any] = {
        "policy": policy(),
        "holdings": (),
        "manual": (),
        "fast": budget(),
    }
    fields.update(overrides)
    return aggregate_refusals(cand, **fields)


def rules(cand: AggregateCandidate, **overrides: Any) -> tuple[AggregateRule, ...]:
    return tuple(item.rule for item in refusals(cand, **overrides))


def bybit_account(**overrides: Any) -> AccountState:
    fields: dict[str, Any] = {
        "venue_id": VenueId.BYBIT,
        "pools": (
            make_pool(
                venue=ContractVenue.BYBIT_LINEAR,
                wallet_balance=D(2_000),
                margin_balance=D(2_000),
                available_balance=D(2_000),
            ),
        ),
    }
    fields.update(overrides)
    return make_account(**fields)


def okx_account(**overrides: Any) -> AccountState:
    fields: dict[str, Any] = {
        "venue_id": VenueId.OKX,
        "pools": (make_pool(venue=ContractVenue.OKX_SWAP),),
    }
    fields.update(overrides)
    return make_account(**fields)


def three_venues(
    *,
    bybit: AccountState | None = None,
    activations: tuple[VenueActivationFacts, ...] = (),
    book: RiskBook = RiskBook.PAPER,
) -> RiskInputs:
    """Binance and OKX flat with 10,000 USDT each, Bybit with 2,000 USDT (holding what
    ``bybit`` holds), every instrument of ``SPECS`` priced, on ``book``."""
    inputs = book_inputs(
        SPECS,
        accounts=(make_account(), bybit or bybit_account(), okx_account()),
        prices=PRICES,
    )
    update: dict[str, Any] = {"venue_activations": activations, "book": book}
    return inputs.model_copy(update=update).canonical_snapshot()


def unknown(venue: VenueId, *, state: VenueStateName = VenueStateName.UNKNOWN) -> Any:
    return VenueActivationFacts(venue_id=venue, state=state, as_of_utc_ns=NOW_UTC_NS)


def live_three_venues(
    bybit_facts: VenueActivationFacts, *, bybit: AccountState | None = None
) -> RiskInputs:
    """``three_venues`` on the LIVE book: Binance and OKX ACTIVE now, Bybit as ``bybit_facts``."""
    active = tuple(
        unknown(venue, state=VenueStateName.ACTIVE) for venue in (VenueId.BINANCE, VenueId.OKX)
    )
    return three_venues(bybit=bybit, activations=(*active, bybit_facts), book=RiskBook.LIVE)


BYBIT_HOLDS_BTC: Final = bybit_account(
    positions=(held(BYBIT_BTC, quantity=D("0.01"), entry_price=BTC_PRICE),)
)
BYBIT_SHORT_BTC: Final = bybit_account(
    positions=(
        held(
            BYBIT_BTC,
            direction=SHORT,
            quantity=D("0.01"),
            entry_price=BTC_PRICE,
            stop_price=D(105_000),
        ),
    )
)
STALE_SNAPSHOTS: Final = (
    {"reconciled": False},
    {"as_of_utc_ns": NOW_UTC_NS - TERMS.max_account_age_ns - 1},
    {"as_of_utc_ns": NOW_UTC_NS + 1},
)
STALE_IDS: Final = ["unreconciled", "too-old", "from-the-future"]


# ---------------------------------------------------------------------------------------------
# Rule MV-0
# ---------------------------------------------------------------------------------------------


def test_fresh_venues_count_their_equity_and_match_the_book_aggregate() -> None:
    inputs = three_venues()
    standings = venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)
    assert [(item.venue, item.fresh, item.equity) for item in standings] == [
        (VenueId.BINANCE, True, D(10_000)),
        (VenueId.BYBIT, True, D(2_000)),
        (VenueId.OKX, True, D(10_000)),
    ]
    total = aggregate_equity(standings)
    assert total.value == D(22_000)
    assert total.fresh == (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
    assert total.stale == ()
    # One freshness rule: without an UNKNOWN venue, E_agg is the book's AGGREGATE E_size.
    assert total.value == equity_for_sizing(inputs, RiskScope.aggregate(), TERMS)


@pytest.mark.parametrize("update", STALE_SNAPSHOTS, ids=STALE_IDS)
def test_a_stale_snapshot_contributes_zero_and_matches_the_book_aggregate(
    update: dict[str, Any],
) -> None:
    inputs = three_venues(bybit=bybit_account(**update))
    total = aggregate_equity(venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS))
    assert (total.value, total.fresh, total.stale) == (
        D(20_000),
        (VenueId.BINANCE, VenueId.OKX),
        (VenueId.BYBIT,),
    )
    assert total.value == equity_for_sizing(inputs, RiskScope.aggregate(), TERMS)


def test_the_age_boundary_of_a_snapshot_is_still_fresh() -> None:
    inputs = three_venues(bybit=bybit_account(as_of_utc_ns=NOW_UTC_NS - TERMS.max_account_age_ns))
    total = aggregate_equity(venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS))
    assert total.value == D(22_000)


def _stale_of(inputs: RiskInputs) -> tuple[VenueId, ...]:
    return aggregate_equity(venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)).stale


def test_an_unknown_state_makes_a_fresh_snapshot_stale() -> None:
    """MV-0: state UNKNOWN is stale even with a fresh, reconciled snapshot; the book's own
    AGGREGATE E_size (which knows only the snapshot) still counts it."""
    inputs = live_three_venues(unknown(VenueId.BYBIT))
    standings = venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)
    assert [item.venue for item in standings if not item.fresh] == [VenueId.BYBIT]
    assert next(item for item in standings if item.venue is VenueId.BYBIT).equity is None
    assert aggregate_equity(standings).value == D(20_000)
    assert equity_for_sizing(inputs, RiskScope.aggregate(), TERMS) == D(22_000)


def test_activation_facts_older_than_the_state_age_or_from_the_future_are_unknown() -> None:
    old = VenueActivationFacts(
        venue_id=VenueId.BYBIT,
        state=VenueStateName.ACTIVE,
        as_of_utc_ns=NOW_UTC_NS - STATE_AGE_NS - 1,
    )
    assert _stale_of(live_three_venues(old)) == (VenueId.BYBIT,)
    edge = old.model_copy(update={"as_of_utc_ns": NOW_UTC_NS - STATE_AGE_NS})
    assert _stale_of(live_three_venues(edge)) == ()
    future = old.model_copy(update={"as_of_utc_ns": NOW_UTC_NS + 1})
    assert _stale_of(live_three_venues(future)) == (VenueId.BYBIT,)


@pytest.mark.parametrize(
    "state", [state for state in VenueStateName if state is not VenueStateName.UNKNOWN]
)
def test_every_known_state_keeps_a_live_venue_in_the_aggregate(state: VenueStateName) -> None:
    """MV-0 makes only UNKNOWN stale: a PAUSED, DRILL or ENTRY_BLOCKED venue (and every other
    known state) still counts its E_v; the venue layer judges entries on it by its state."""
    total = aggregate_equity(
        venue_standings(
            live_three_venues(unknown(VenueId.BYBIT, state=state)),
            TERMS,
            max_state_age_ns=STATE_AGE_NS,
        )
    )
    assert VenueId.BYBIT in total.fresh
    assert (total.value, total.stale) == (D(22_000), ())


def test_a_live_book_takes_missing_activation_facts_as_unknown() -> None:
    active = (unknown(VenueId.BINANCE, state=VenueStateName.ACTIVE),)
    live = three_venues(activations=active, book=RiskBook.LIVE)
    total = aggregate_equity(venue_standings(live, TERMS, max_state_age_ns=STATE_AGE_NS))
    assert total.stale == (VenueId.BYBIT, VenueId.OKX)
    assert total.value == D(10_000)


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER])
def test_a_book_other_than_live_never_reads_the_venue_state(book: RiskBook) -> None:
    """The state is a LIVE switch (``VenueActivationFacts``; the venue layer's activation gate and
    the R11 collector read it on LIVE only): another book is never stale for want of facts, nor
    for facts that say UNKNOWN or are old, while a stale snapshot still is."""
    assert _stale_of(three_venues(book=book)) == ()
    old = unknown(VenueId.OKX).model_copy(update={"as_of_utc_ns": NOW_UTC_NS - STATE_AGE_NS - 1})
    assert _stale_of(three_venues(activations=(unknown(VenueId.BYBIT), old), book=book)) == ()
    unreconciled = three_venues(bybit=bybit_account(reconciled=False), book=book)
    assert _stale_of(unreconciled) == (VenueId.BYBIT,)


def test_a_kraken_usd_pool_fails_closed_until_kr12_converts_it() -> None:
    """No USD amount is added to the USDT amounts (Kraken plan rule 8): a USD pool has no index,
    so its venue's E_v cannot be formed and the standings refuse (CALC_FAILURE) until KR12."""
    kraken = make_account(
        venue_id=VenueId.KRAKEN, pools=(make_pool(venue=ContractVenue.KRAKEN_PF, asset="USD"),)
    )
    inputs = book_inputs(SPECS, accounts=(make_account(), kraken), prices=PRICES)
    with pytest.raises(BookError) as raised:
        venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)
    assert raised.value.code is RiskCode.CALC_FAILURE


def test_a_venue_without_a_snapshot_has_no_standing() -> None:
    inputs = book_inputs(SPECS, accounts=(make_account(),), prices=PRICES)
    standings = venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)
    assert [item.venue for item in standings] == [VenueId.BINANCE]


def test_a_fresh_venue_whose_equity_cannot_be_formed_fails_closed() -> None:
    coin_pool = make_pool(venue=ContractVenue.COIN_M, asset="DOGE")
    inputs = book_inputs(
        SPECS, accounts=(make_account(pools=(make_pool(), coin_pool)),), prices=PRICES
    )
    with pytest.raises(BookError) as raised:
        venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS)
    assert raised.value.code is RiskCode.CALC_FAILURE


def test_a_standing_carries_an_equity_exactly_when_it_is_fresh() -> None:
    with pytest.raises(AggregateError, match="stale venue contributes no equity"):
        VenueStanding(venue=VenueId.OKX, fresh=False, equity=D(1))
    wrong: tuple[Any, ...] = (None, D(-1), D("NaN"), 1)
    for equity in wrong:
        with pytest.raises(AggregateError):
            VenueStanding(venue=VenueId.OKX, fresh=True, equity=equity)
    with pytest.raises(AggregateError, match="one standing"):
        aggregate_equity(
            (*fresh_standings(), VenueStanding(venue=VenueId.OKX, fresh=False, equity=None))
        )
    with pytest.raises(AggregateError, match="state age"):
        venue_standings(three_venues(), TERMS, max_state_age_ns=-1)


# ---------------------------------------------------------------------------------------------
# The golden of the plan: one UNKNOWN venue holding BTC
# ---------------------------------------------------------------------------------------------


def _btc_and_eth_everywhere(
    holdings: tuple[CoinHolding, ...],
) -> tuple[
    dict[VenueId, tuple[AggregateRefusal, ...]], dict[VenueId, tuple[AggregateRefusal, ...]]
]:
    btc = {
        venue: refusals(candidate(key, "BTC"), holdings=holdings) for venue, key in BTC_KEY.items()
    }
    eth = {
        venue: refusals(candidate(key, "ETH"), holdings=holdings) for venue, key in ETH_KEY.items()
    }
    return btc, eth


@pytest.mark.parametrize("bybit", [BYBIT_HOLDS_BTC, BYBIT_SHORT_BTC], ids=["long", "short"])
def test_golden_one_unknown_venue_holding_btc_refuses_btc_elsewhere_and_allows_eth(
    bybit: AccountState,
) -> None:
    """On the LIVE book Bybit holds 0.01 BTC (long, or short: no hedge credit) and its state is
    UNKNOWN: it contributes 0 to E_agg, its BTC still counts, so this layer refuses BTC on Binance
    and OKX (one bet per coin) while ETH stays allowed there. An entry on Bybit itself gets no code
    from this layer: the venue layer's LIVE activation gate refuses it (VENUE_STATE_UNKNOWN), so
    the composed decide of MV14b refuses BTC everywhere."""
    inputs = live_three_venues(unknown(VenueId.BYBIT), bybit=bybit)
    total = aggregate_equity(venue_standings(inputs, TERMS, max_state_age_ns=STATE_AGE_NS))
    assert (total.value, total.fresh, total.stale) == (
        D(20_000),
        (VenueId.BINANCE, VenueId.OKX),
        (VenueId.BYBIT,),
    )
    holdings = coin_holdings(book_exposures(inputs, TERMS))
    assert holdings == (CoinHolding(BYBIT_BTC.key, "BTC"),)
    btc, eth = _btc_and_eth_everywhere(holdings)
    one_bet = (AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BYBIT,)),)
    assert (btc[VenueId.BINANCE], btc[VenueId.OKX], btc[VenueId.BYBIT]) == (one_bet, one_bet, ())
    assert refusal_codes(btc[VenueId.BINANCE]) == (RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,)
    assert eth == dict.fromkeys(ETH_KEY, ())
    # The facts on which the venue layer refuses Bybit itself (risk_evaluate activation gate).
    assert inputs.book is RiskBook.LIVE
    facts = inputs.activation_of(VenueId.BYBIT)
    assert facts is not None
    assert facts.state is VenueStateName.UNKNOWN


@pytest.mark.parametrize("update", STALE_SNAPSHOTS, ids=STALE_IDS)
def test_a_stale_snapshot_still_holds_its_coin_in_the_one_bet_rule(update: dict[str, Any]) -> None:
    """MV-0 end to end: a venue stale by its snapshot contributes 0 to E_agg but its BTC still
    counts at its last reconciled quantities (never a zero account)."""
    inputs = three_venues(bybit=bybit_account(positions=BYBIT_HOLDS_BTC.positions, **update))
    assert _stale_of(inputs) == (VenueId.BYBIT,)
    holdings = coin_holdings(book_exposures(inputs, TERMS))
    assert holdings == (CoinHolding(BYBIT_BTC.key, "BTC"),)
    btc, eth = _btc_and_eth_everywhere(holdings)
    one_bet = (AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BYBIT,)),)
    assert (btc[VenueId.BINANCE], btc[VenueId.OKX], btc[VenueId.BYBIT]) == (one_bet, one_bet, ())
    assert eth == dict.fromkeys(ETH_KEY, ())


def test_the_golden_candidate_comes_from_the_intent_and_its_confirmed_coin() -> None:
    inputs = live_three_venues(unknown(VenueId.BYBIT), bybit=BYBIT_HOLDS_BTC)
    built = candidate_of(make_intent(), inputs, effect=INCREASING, fast=False)
    assert built == candidate(BINANCE_BTC.key, "BTC")
    okx = make_intent(venue="OKX_SWAP", symbol=OKX_ETH.symbol, reference_symbol="ETHUSDT")
    assert candidate_of(okx, inputs, effect=INCREASING, fast=True) == candidate(
        OKX_ETH.key, "ETH", fast=True
    )
    assert candidate_of(okx, inputs, effect=REDUCING, fast=True) is None
    unknown_symbol = make_intent(symbol="SOLUSDT", reference_symbol="SOLUSDT")
    with pytest.raises(AggregateError, match="not known"):
        candidate_of(unknown_symbol, inputs, effect=INCREASING, fast=False)
    with pytest.raises(AggregateError, match="IntentEffect"):
        candidate_of(make_intent(), inputs, effect="RISK_REDUCING", fast=False)  # type: ignore[arg-type]


@pytest.mark.parametrize("match", [CoinMatch.UNMAPPED, CoinMatch.CONFLICT, CoinMatch.ALIAS_SUSPECT])
def test_a_reduction_never_reads_the_coin_map(match: CoinMatch) -> None:
    """INV-20 at the seam: a held instrument whose map row is no longer MATCHED (for example the
    H-FV8 reclassification of a gold token) can still be closed; the layer reads neither the
    instrument nor the map for a reduction, while an entry on it fails closed (CALC_FAILURE)."""
    rows = tuple(
        CoinMappingFacts(
            venue=spec.venue,
            symbol=spec.symbol,
            match=match if spec is BINANCE_BTC else CoinMatch.MATCHED,
            coin=None if spec is BINANCE_BTC else spec.base_asset,
            multiplier=None if spec is BINANCE_BTC else D(1),
            reference_symbol=None if spec is BINANCE_BTC else f"{spec.base_asset}USDT",
            as_of_ms=NOW_UTC_NS // 1_000_000,
        )
        for spec in SPECS
    )
    inputs = three_venues().model_copy(update={"coin_mappings": rows})
    assert candidate_of(make_intent(), inputs, effect=REDUCING, fast=False) is None
    with pytest.raises(BookError) as raised:
        candidate_of(make_intent(), inputs, effect=INCREASING, fast=False)
    assert raised.value.code is RiskCode.CALC_FAILURE
    unheld = make_intent(symbol="SOLUSDT", reference_symbol="SOLUSDT")
    assert candidate_of(unheld, inputs, effect=REDUCING, fast=False) is None


# ---------------------------------------------------------------------------------------------
# The one-bet rule
# ---------------------------------------------------------------------------------------------


def _row(kind: ExposureKind, key: InstrumentKey | None, coin: str, **overrides: Any) -> Exposure:
    segment = ContractVenue.USD_M if key is None else key.segment
    fields: dict[str, Any] = {
        "kind": kind,
        "venue": venue_of(segment),
        "segment": segment,
        "symbol": None if key is None else key.symbol,
        "side": LONG,
        "underlying": coin,
        "cluster": coin,
        "family": None if key is None else ContractFamily.CRYPTO_PERPETUAL,
        "sectors": (),
        "margin_asset": "USDT",
        "notional": D(100),
        "delta": D(100),
        "risk": D(1),
        "stress": D(1),
        "margin": D(10),
    }
    fields.update(overrides)
    return Exposure(**fields)


@pytest.mark.parametrize("side", [LONG, SHORT])
@pytest.mark.parametrize(
    "kind", [ExposureKind.POSITION, ExposureKind.WORKING_ENTRY, ExposureKind.RESERVATION]
)
def test_a_position_an_entry_or_a_reservation_on_another_venue_is_a_bet(
    kind: ExposureKind, side: PositionDirection
) -> None:
    signed = D(100) if side is LONG else D(-100)
    row = _row(kind, BYBIT_BTC.key, "BTC", side=side, notional=signed, delta=signed)
    held_rows = coin_holdings((row,))
    assert held_rows == (CoinHolding(BYBIT_BTC.key, "BTC"),)
    found = refusals(candidate(BINANCE_BTC.key, "BTC"), holdings=held_rows)
    assert found == (AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BYBIT,)),)
    assert found[0].code is RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE


def test_collateral_and_candidate_rows_are_not_bets() -> None:
    collateral = _row(ExposureKind.COLLATERAL, None, "BTC")
    cand = _row(ExposureKind.CANDIDATE, OKX_BTC.key, "BTC")
    assert coin_holdings((collateral, cand)) == ()
    with pytest.raises(AggregateError, match="not an Exposure"):
        coin_holdings((CoinHolding(OKX_BTC.key, "BTC"),))  # type: ignore[arg-type]


def test_every_other_venue_that_holds_the_coin_is_named_and_the_own_venue_is_not() -> None:
    held_rows = (
        CoinHolding(OKX_BTC.key, "BTC"),
        CoinHolding(BYBIT_BTC.key, "BTC"),
        CoinHolding(BINANCE_BTC.key, "BTC"),
        CoinHolding(OKX_ETH.key, "ETH"),
    )
    found = refusals(candidate(BINANCE_BTC.key, "BTC"), holdings=held_rows)
    assert found == (AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BYBIT, VenueId.OKX)),)
    # The holding venue itself is the venue layer's (an ADD routes there), whichever of its
    # instruments of the coin holds it: one venue per underlying, not one instrument.
    own = refusals(candidate(BINANCE_BTC.key, "BTC"), holdings=(held_rows[2],))
    assert own == ()
    other_instrument = (CoinHolding(COIN_M_BTC, "BTC"),)
    assert refusals(candidate(BINANCE_BTC.key, "BTC"), holdings=other_instrument) == ()
    # Another coin on another venue is no second bet.
    assert refusals(candidate(BINANCE_ETH.key, "ETH"), holdings=held_rows[:3]) == ()


def test_an_opposite_bet_on_another_venue_is_refused_no_hedge_credit() -> None:
    """A short on Bybit against a long on Binance is a second bet, never a hedge credit; the
    aggregate book sums both legs gross."""
    long_row = _row(ExposureKind.POSITION, BINANCE_BTC.key, "BTC")
    short_row = _row(
        ExposureKind.POSITION, BYBIT_BTC.key, "BTC", side=SHORT, notional=D(-100), delta=D(-100)
    )
    found = refusals(candidate(BYBIT_BTC.key, "BTC"), holdings=coin_holdings((long_row,)))
    assert found == (AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BINANCE,)),)
    # The mirror: the short on Bybit refuses a BTC entry on Binance (the candidate carries no
    # side: whatever side either bet takes, it is a second bet).
    assert refusals(candidate(BINANCE_BTC.key, "BTC"), holdings=coin_holdings((short_row,))) == (
        AggregateRefusal(AggregateRule.ONE_BET, (VenueId.BYBIT,)),
    )
    both = book_metrics(
        scope=RiskScope.aggregate(), equity=D(10_000), exposures=(long_row, short_row)
    )
    assert both.underlyings["BTC"].gross == D(200)
    assert both.gross == D(200)


def test_the_one_bet_rule_is_off_only_when_his_key_says_so() -> None:
    held_rows = (CoinHolding(BYBIT_BTC.key, "BTC"),)
    cand = candidate(BINANCE_BTC.key, "BTC")
    assert rules(cand, holdings=held_rows) == (AggregateRule.ONE_BET,)
    assert rules(cand, holdings=held_rows, policy=policy(one_venue_per_underlying=False)) == ()


# ---------------------------------------------------------------------------------------------
# The manual lock
# ---------------------------------------------------------------------------------------------


def test_the_coin_lock_spans_every_venue_and_every_instrument_of_the_coin() -> None:
    manual = (CoinHolding(OKX_BTC.key, "BTC"),)
    for key in BTC_KEY.values():
        found = refusals(candidate(key, "BTC"), manual=manual)
        assert AggregateRefusal(AggregateRule.MANUAL_LOCK, (VenueId.OKX,)) in found
    # Another instrument of the coin on the venue of his trade, and the one-bet rule off.
    same_venue = refusals(
        candidate(COIN_M_BTC, "BTC"),
        manual=(CoinHolding(BINANCE_BTC.key, "BTC"),),
        policy=policy(one_venue_per_underlying=False),
    )
    assert same_venue == (AggregateRefusal(AggregateRule.MANUAL_LOCK, (VenueId.BINANCE,)),)
    assert same_venue[0].code is RiskCode.POSITION_CONFLICT
    assert refusals(candidate(BINANCE_ETH.key, "ETH"), manual=manual) == ()


def test_the_symbol_scope_locks_only_the_same_instrument() -> None:
    scope = policy(lock_scope=LockScope.SYMBOL)
    manual = (CoinHolding(OKX_BTC.key, "BTC"),)
    assert rules(candidate(OKX_BTC.key, "BTC"), manual=manual, policy=scope) == (
        AggregateRule.MANUAL_LOCK,
    )
    assert rules(candidate(BINANCE_BTC.key, "BTC"), manual=manual, policy=scope) == ()
    same_symbol_other_venue = (CoinHolding(BYBIT_BTC.key, "BTC"),)
    assert BYBIT_BTC.symbol == BINANCE_BTC.symbol
    assert (
        rules(candidate(BINANCE_BTC.key, "BTC"), manual=same_symbol_other_venue, policy=scope) == ()
    )


def test_his_own_manual_intent_is_never_locked_by_his_manual_trades() -> None:
    manual = (CoinHolding(OKX_BTC.key, "BTC"),)
    mine = candidate(BINANCE_BTC.key, "BTC", origin=IntentOrigin.MANUAL)
    assert refusals(mine, manual=manual) == ()


# ---------------------------------------------------------------------------------------------
# His switch, the stale candidate venue, the FAST budget
# ---------------------------------------------------------------------------------------------


def test_a_switch_off_refuses_entries_on_that_venue_only() -> None:
    switches = dict.fromkeys(VenueId, True)
    switches[VenueId.BYBIT] = False
    off = policy(trading_enabled=switches)
    assert refusals(candidate(BYBIT_ETH.key, "ETH"), policy=off) == (
        AggregateRefusal(AggregateRule.VENUE_SWITCH_OFF, (VenueId.BYBIT,)),
    )
    assert refusals(candidate(BINANCE_ETH.key, "ETH"), policy=off) == ()
    assert RULE_CODES[AggregateRule.VENUE_SWITCH_OFF] is RiskCode.VENUE_NOT_ACTIVE


def test_no_rule_repeats_the_venue_layers_codes_for_a_stale_venue() -> None:
    """A stale candidate venue is refused by the venue layer (CALC_FAILURE, RECONCILIATION_PENDING
    or, on LIVE, VENUE_STATE_UNKNOWN); this layer gives none of those codes, so a verdict with
    Binance alone keeps exactly its P4 codes once MV14b takes the union."""
    venue_layer = {
        RiskCode.CALC_FAILURE,
        RiskCode.RECONCILIATION_PENDING,
        RiskCode.VENUE_STATE_UNKNOWN,
    }
    assert not set(RULE_CODES.values()) & venue_layer


def test_fast_commitments_are_counted_only_on_the_selected_venue() -> None:
    fast = candidate(OKX_ETH.key, "ETH", fast=True)
    one_each = budget(
        uses=(
            FastUse(venue=VenueId.BINANCE, trades=1, day_loss_usd=D(0)),
            FastUse(venue=VenueId.BYBIT, trades=1, day_loss_usd=D(0)),
            FastUse(venue=VenueId.OKX, trades=0, day_loss_usd=D(0)),  # a row, nothing used
        )
    )
    assert refusals(fast, fast=one_each) == ()
    own_full = replace(
        one_each, uses=(*one_each.uses[:2], FastUse(venue=VenueId.OKX, trades=2, day_loss_usd=D(0)))
    )
    assert refusals(fast, fast=own_full) == (
        AggregateRefusal(AggregateRule.FAST_POSITIONS, (VenueId.OKX,)),
    )
    assert refusals(fast, fast=own_full)[0].code is RiskCode("RISK.LIMIT_OPEN_POSITIONS")
    one = budget(uses=(FastUse(venue=VenueId.BYBIT, trades=1, day_loss_usd=D(0)),))
    assert refusals(fast, fast=one) == ()
    # A plan entry (not fast) is outside the fast budget.
    assert refusals(candidate(OKX_ETH.key, "ETH"), fast=one_each) == ()


def test_old_summed_fast_money_is_display_data_without_global_stop_authority() -> None:
    """The selected venue's guard owns its money budget, independently of this old summary."""
    fast = candidate(OKX_ETH.key, "ETH", fast=True)

    def split(total: str) -> FastBudget:
        half = D(total) / 2
        return budget(
            uses=(
                FastUse(venue=VenueId.BINANCE, trades=0, day_loss_usd=half),
                FastUse(venue=VenueId.OKX, trades=0, day_loss_usd=D(total) - half),
            )
        )

    assert split("400").loss_cap_usd == Fraction(400)
    assert refusals(fast, fast=split("399.99")) == ()
    assert refusals(fast, fast=split("400")) == ()
    assert refusals(fast, fast=split("40000")) == ()
    assert refusals(candidate(OKX_ETH.key, "ETH"), fast=split("400")) == ()


def test_the_fast_budget_refuses_bad_inputs() -> None:
    use = FastUse(venue=VenueId.OKX, trades=0, day_loss_usd=D(0))
    for overrides in (
        {"max_trades": 0},
        {"daily_loss_fraction": D(0)},
        {"daily_loss_fraction": D("1.01")},
        {"day_start_equity_usd": D(-1)},
        {"uses": (use, use)},
        {"uses": [use]},
    ):
        with pytest.raises(AggregateError):
            budget(**overrides)
    for fields in (
        {"trades": -1, "day_loss_usd": D(0)},
        {"trades": True, "day_loss_usd": D(0)},
        {"trades": 0, "day_loss_usd": D(-1)},
        {"trades": 0, "day_loss_usd": 0},
    ):
        with pytest.raises(AggregateError):
            FastUse(venue=VenueId.OKX, **fields)


# ---------------------------------------------------------------------------------------------
# A risk-reducing intent is never refused; the order of the refusals
# ---------------------------------------------------------------------------------------------


def _everything_adverse() -> dict[str, Any]:
    switches = dict.fromkeys(VenueId, False)
    return {
        "policy": policy(trading_enabled=switches),
        "holdings": (CoinHolding(BINANCE_BTC.key, "BTC"),),
        "manual": (CoinHolding(OKX_BTC.key, "BTC"),),
        "fast": budget(uses=(FastUse(venue=VenueId.OKX, trades=2, day_loss_usd=D(400)),)),
    }


def test_every_rule_refuses_a_risk_increasing_intent_in_catalogue_order() -> None:
    found = refusals(candidate(OKX_BTC.key, "BTC", fast=True), **_everything_adverse())
    assert [item.rule for item in found] == [
        rule for rule in AggregateRule if rule is not AggregateRule.FAST_LOSS
    ]
    assert refusal_codes(found) == (
        RiskCode.LIMIT_OPEN_POSITIONS,
        RiskCode.POSITION_CONFLICT,
        RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE,
        RiskCode.VENUE_NOT_ACTIVE,
    )


@pytest.mark.parametrize("origin", list(IntentOrigin))
@pytest.mark.parametrize("fast", [False, True])
@pytest.mark.parametrize("venue", list(BTC_KEY))
def test_a_risk_reducing_intent_is_never_refused(
    origin: IntentOrigin, fast: bool, venue: VenueId
) -> None:
    """INV-20: whatever the switch, bets, manual lock and fast budget say."""
    reducing = candidate(BTC_KEY[venue], "BTC", origin=origin, fast=fast, effect=REDUCING)
    assert refusals(reducing, **_everything_adverse()) == ()
    assert refusals(
        candidate(BTC_KEY[venue], "BTC", origin=origin, fast=fast), **_everything_adverse()
    )


def test_the_refusals_check_their_inputs() -> None:
    cand = candidate(BINANCE_BTC.key, "BTC")
    with pytest.raises(AggregateError, match="AggregateCandidate"):
        refusals(object())  # type: ignore[arg-type]
    with pytest.raises(AggregateError, match="own types"):
        refusals(cand, policy=object())
    with pytest.raises(AggregateError, match="own types"):
        refusals(cand, fast=object())
    with pytest.raises(AggregateError, match="holdings"):
        refusals(cand, holdings=(BINANCE_BTC.key,))
    with pytest.raises(AggregateError, match="manual"):
        refusals(cand, manual=("BTC",))
    with pytest.raises(AggregateError, match="AggregateRefusal"):
        refusal_codes((AggregateRule.ONE_BET,))  # type: ignore[arg-type]
    for bad in (
        {"coin": "btc"},
        {"key": "USD_M:BTCUSDT"},
        {"fast": 1},
        {"origin": "AI"},
        {"effect": "RISK_INCREASING"},
    ):
        fields: dict[str, Any] = {"key": BINANCE_BTC.key, "coin": "BTC", **bad}
        with pytest.raises(AggregateError):
            candidate(**fields)
    with pytest.raises(AggregateError):
        CoinHolding(BINANCE_BTC.key, "B-TC")


def test_every_rule_has_its_code() -> None:
    assert set(RULE_CODES) == set(AggregateRule)
    assert RULE_CODES[AggregateRule.ONE_BET] is RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE


# ---------------------------------------------------------------------------------------------
# NAV ledger flows across venue activation and removal
# ---------------------------------------------------------------------------------------------


def _check_flow_neutral(before: NavLedger, after: NavLedger, flow: Fraction) -> None:
    """MVP-6 by a Fraction oracle: NAV, drawdown and R - E unchanged, units by F / NAV, R by F."""
    assert after.nav.fraction == before.nav.fraction
    assert after.drawdown == before.drawdown
    gap = Fraction(before.reference_capital) - Fraction(before.equity)
    assert Fraction(after.reference_capital) - Fraction(after.equity) == gap
    assert after.units.fraction == before.units.fraction + flow / before.nav.fraction
    assert Fraction(after.reference_capital) == Fraction(before.reference_capital) + flow


def test_golden_nav_activation_keeps_nav_and_drawdown() -> None:
    """The plan's COMPUTED example: 600 USD falls to 570 (NAV 19/20, drawdown 1/20); a 200 USD
    venue is connected: NAV stays 19/20 and the drawdown stays 1/20."""
    aggregate = NavLedger.start(D(600)).mark(D(570))
    assert (aggregate.nav.fraction, aggregate.drawdown) == (Fraction(19, 20), Fraction(1, 20))
    joined = activate_venue(aggregate, equity=D(200))
    assert joined.aggregate.nav.fraction == Fraction(19, 20)
    assert joined.aggregate.drawdown == Fraction(1, 20)
    assert (joined.aggregate.equity, joined.aggregate.reference_capital) == (D(770), D(800))
    assert joined.aggregate.units.fraction == Fraction(15_400, 19)
    _check_flow_neutral(aggregate, joined.aggregate, Fraction(200))
    assert joined.venue == NavLedger.start(D(200))
    assert joined.venue.nav.fraction == 1


def test_the_first_venue_starts_the_aggregate_ledger() -> None:
    first = activate_venue(None, equity=D(600))
    assert first.aggregate == NavLedger.start(D(600)) == first.venue
    wrong: tuple[Any, ...] = (D(0), D(-1), 600, D("NaN"))
    for equity in wrong:
        with pytest.raises(AggregateError):
            activate_venue(None, equity=equity)
    with pytest.raises(AggregateError, match="NavLedger"):
        activate_venue(object(), equity=D(1))  # type: ignore[arg-type]


def test_golden_venue_removal_keeps_nav_and_drawdown() -> None:
    """770 at NAV 19/20; the venue leaves with 190: E 580, R 610, NAV 19/20, drawdown 1/20."""
    joined = activate_venue(NavLedger.start(D(600)).mark(D(570)), equity=D(200))
    leaving = joined.venue.mark(D(190))
    after = remove_venue(joined.aggregate, venue=leaving)
    assert after is not None
    assert (after.equity, after.reference_capital) == (D(580), D(610))
    assert after.nav.fraction == Fraction(19, 20)
    assert after.drawdown == Fraction(1, 20)
    _check_flow_neutral(joined.aggregate, after, Fraction(-190))


def test_the_last_venue_retires_the_aggregate_and_no_venue_leaves_with_more() -> None:
    only = activate_venue(None, equity=D(500))
    assert remove_venue(only.aggregate, venue=only.venue) is None
    with pytest.raises(AggregateError, match="more than the aggregate"):
        remove_venue(only.aggregate, venue=NavLedger.start(D("500.01")))
    with pytest.raises(StateError):
        remove_venue(only.aggregate.mark(D(0)), venue=NavLedger.start(D(1)))
    with pytest.raises(AggregateError, match="NavLedger"):
        remove_venue(only.aggregate, venue=object())  # type: ignore[arg-type]


@pytest.mark.parametrize("amount", ["150", "-75.5", "0.01"])
def test_a_deposit_or_withdrawal_on_one_venue_is_neutral_in_both_ledgers(amount: str) -> None:
    joined = activate_venue(NavLedger.start(D(600)).mark(D(570)), equity=D(200))
    venue = joined.venue.mark(D(230))  # the venue gained 15%: NAV 23/20
    ledgers = VenueLedgers(venue, joined.aggregate.mark(D(800)))
    moved = venue_flow(ledgers, D(amount))
    _check_flow_neutral(ledgers.venue, moved.venue, Fraction(D(amount)))
    _check_flow_neutral(ledgers.aggregate, moved.aggregate, Fraction(D(amount)))
    with pytest.raises(AggregateError):
        venue_flow(ledgers, 1)  # type: ignore[arg-type]
    with pytest.raises(AggregateError):
        venue_flow((venue, venue), D(1))  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The policy and its keys; the direction rows; the limit set
# ---------------------------------------------------------------------------------------------

SWITCH_NAMES: Final[Mapping[str, str]] = {
    "BINANCE": "venue.binance.trading_enabled",
    "BYBIT": "venue.bybit.trading_enabled",
    "OKX": "venue.okx.trading_enabled",
    "KRAKEN": "venue.kraken.trading_enabled",
}
"""The switch of each venue, typed in: the three of the multi-venue plan (MV14) and Kraken's
(Kraken plan: "a venue.* switch"), for whichever of them ``VenueId`` holds; a venue appended to
``VenueId`` without a row here fails (``KeyError``)."""
DEFAULT_VALUES: Final[Mapping[str, object]] = {
    "risk.limits.agg.one_venue_per_underlying": True,
    "exec.manual.lock_scope": LockScope.UNDERLYING,
    **{SWITCH_NAMES[venue.value]: True for venue in VenueId},
}
"""The plan's values of every aggregate key, typed in (a key appended without a row fails)."""


class _ReadLog(dict[str, object]):
    """A values mapping that records every key read by item."""

    def __init__(self, values: Mapping[str, object]) -> None:
        super().__init__(values)
        self.read: set[str] = set()

    def __getitem__(self, key: str) -> object:
        self.read.add(key)
        return super().__getitem__(key)


def test_the_aggregate_keys_are_spelled_as_the_plan_names_them() -> None:
    assert tuple(DEFAULT_VALUES) == AGGREGATE_KEYS
    assert ONE_VENUE_PER_UNDERLYING_KEY == "risk.limits.agg.one_venue_per_underlying"
    assert MANUAL_LOCK_SCOPE_KEY == "exec.manual.lock_scope"
    assert [venue_switch_key(venue) for venue in VenueId] == [
        SWITCH_NAMES[venue.value] for venue in VenueId
    ]
    assert set(SWITCH_NAMES.values()) >= {
        "venue.binance.trading_enabled",
        "venue.bybit.trading_enabled",
        "venue.okx.trading_enabled",
    }
    assert AGGREGATE_LIMIT_KEYS == (ONE_VENUE_PER_UNDERLYING_KEY,)
    with pytest.raises(TypeError):
        venue_switch_key("BINANCE")  # type: ignore[arg-type]


def test_the_policy_reads_every_aggregate_key_by_its_exact_name_and_nothing_else() -> None:
    values = _ReadLog({**DEFAULT_VALUES, "risk.limits.max_leverage": 5, "venue.other": False})
    built = AggregatePolicy.from_values(values)
    assert values.read == set(AGGREGATE_KEYS)
    assert built == policy()
    assert built.to_values() == dict(DEFAULT_VALUES)
    assert AggregatePolicy.from_values(built.to_values()) == built


@pytest.mark.parametrize("name", AGGREGATE_KEYS)
def test_the_policy_defaults_no_key(name: str) -> None:
    values = {key: value for key, value in DEFAULT_VALUES.items() if key != name}
    with pytest.raises(AggregateError, match=f"aggregate keys missing: {name}"):
        AggregatePolicy.from_values(values)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("risk.limits.agg.one_venue_per_underlying", 1),
        ("risk.limits.agg.one_venue_per_underlying", "true"),
        ("exec.manual.lock_scope", "UNDERLYING"),
        ("exec.manual.lock_scope", None),
        ("venue.okx.trading_enabled", 0),
        ("venue.binance.trading_enabled", None),
    ],
)
def test_the_policy_takes_exact_types(name: str, value: object) -> None:
    with pytest.raises(AggregateError, match=name):
        AggregatePolicy.from_values({**DEFAULT_VALUES, name: value})


def test_the_policy_switches_are_total_over_the_venues() -> None:
    partial = {venue: True for venue in VenueId if venue is not VenueId.OKX}
    with pytest.raises(AggregateError, match="every VenueId"):
        policy(trading_enabled=partial)
    with pytest.raises(AggregateError, match="every VenueId"):
        policy(trading_enabled={**dict.fromkeys(VenueId, True), "OTHER": True})
    # The constructor checks the exact types itself (MV14b may build the policy directly).
    with pytest.raises(AggregateError, match=r"venue\.okx\.trading_enabled"):
        policy(trading_enabled={**dict.fromkeys(VenueId, True), VenueId.OKX: 1})
    with pytest.raises(AggregateError, match=r"one_venue_per_underlying"):
        policy(one_venue_per_underlying=1)
    with pytest.raises(AggregateError, match=r"lock_scope"):
        policy(lock_scope="UNDERLYING")
    frozen = policy()
    with pytest.raises(TypeError):
        frozen.trading_enabled[VenueId.OKX] = False  # type: ignore[index]
    with pytest.raises(AggregateError):
        frozen.enabled("OKX")  # type: ignore[arg-type]


def test_the_direction_rows_name_exactly_the_aggregate_keys() -> None:
    assert tuple(AGGREGATE_DIRECTIONS) == AGGREGATE_KEYS
    assert AGGREGATE_DIRECTIONS[ONE_VENUE_PER_UNDERLYING_KEY] is LimitDirection.TRUE_IS_TIGHTER
    assert AGGREGATE_DIRECTIONS[MANUAL_LOCK_SCOPE_KEY] is LimitDirection.UNDERLYING_IS_TIGHTER
    for venue in VenueId:
        assert AGGREGATE_DIRECTIONS[venue_switch_key(venue)] is LimitDirection.FALSE_IS_TIGHTER
    # The limit set's own table is untouched: it still names exactly the limit set's keys.
    assert set(LIMIT_DIRECTIONS) == set(LIMIT_KEYS)
    assert not set(AGGREGATE_KEYS) & set(LIMIT_KEYS)


LOOSENINGS: Final = (
    (ONE_VENUE_PER_UNDERLYING_KEY, False),
    (MANUAL_LOCK_SCOPE_KEY, LockScope.SYMBOL),
    *((venue_switch_key(venue), True) for venue in VenueId),
)


@pytest.mark.parametrize(("name", "looser"), LOOSENINGS, ids=[name for name, _ in LOOSENINGS])
def test_tighter_or_equal_finds_each_loosening_of_an_aggregate_key(
    name: str, looser: object
) -> None:
    """The P4 R2 law for the aggregate keys: the looser value of a key is named, the reference
    against itself and the tightest values against it are not."""
    tightest: dict[str, object] = {
        ONE_VENUE_PER_UNDERLYING_KEY: True,
        MANUAL_LOCK_SCOPE_KEY: LockScope.UNDERLYING,
        **{venue_switch_key(venue): False for venue in VenueId},
    }
    loosest = {**tightest, name: looser}
    assert aggregate_looser_keys(loosest, tightest) == (name,)
    assert aggregate_looser_keys(tightest, loosest) == ()
    assert aggregate_looser_keys(tightest, tightest) == ()
    assert aggregate_looser_keys(loosest, loosest) == ()


def test_tighter_or_equal_of_aggregate_keys_refuses_missing_or_mistyped_values() -> None:
    values = dict(DEFAULT_VALUES)
    with pytest.raises(ValueError, match=r"aggregate keys missing: exec\.manual\.lock_scope"):
        aggregate_looser_keys(
            {k: v for k, v in values.items() if k != MANUAL_LOCK_SCOPE_KEY}, values
        )
    for name, wrong in (
        (ONE_VENUE_PER_UNDERLYING_KEY, 1),
        (MANUAL_LOCK_SCOPE_KEY, "UNDERLYING"),
        (venue_switch_key(VenueId.OKX), "false"),
    ):
        with pytest.raises(TypeError):
            aggregate_looser_keys({**values, name: wrong}, values)


def test_the_limit_set_leaves_the_aggregate_limit_alone_and_refuses_other_unknown_keys() -> None:
    """The one-bet key lives in ``risk.limits.`` (his hard limit) but not in the limit set, whose
    hash (and every P4 golden) stays as it was: the set accepts it among its values and does not
    read it; any other unknown ``risk.limits.`` key is still refused."""
    reference = make_limits()
    for flag in (True, False):
        values = _ReadLog({**LIMIT_VALUES, ONE_VENUE_PER_UNDERLYING_KEY: flag})
        built = RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
        assert built.content_hash == reference.content_hash
        assert ONE_VENUE_PER_UNDERLYING_KEY not in values.read
        assert ONE_VENUE_PER_UNDERLYING_KEY not in built.to_values()
    for name in ("risk.limits.agg.one_venue_per_coin", "risk.limits.agg"):
        with pytest.raises(ValueError, match=f"unknown: {name}"):
            RiskLimitSet.from_values(
                {**LIMIT_VALUES, name: True}, status=LimitSetStatus.REGISTRY_DEFAULT
            )


# ---------------------------------------------------------------------------------------------
# What the layer must NOT do (plan MV14 "Must NOT")
# ---------------------------------------------------------------------------------------------

MODULE: Final = PROJECT_ROOT / "src" / "trader_domain" / "risk_aggregate.py"


ALLOWED_DOMAIN_IMPORTS: Final = frozenset(
    {
        "trader_domain.risk_book",
        "trader_domain.risk_codes",
        "trader_domain.risk_inputs",
        "trader_domain.risk_intent",
        "trader_domain.risk_limits",
        "trader_domain.risk_state",
        "trader_domain.venues",
    }
)
"""The layer's original project modules; KR12's pure named imports are checked separately."""

PURE_KR12_IMPORTS: Final = {
    "trader_domain.risk_money": frozenset({"MONEY_QUANTUM"}),
    "trader_domain.settlement": frozenset(
        {
            "BasisReading",
            "FxRole",
            "SettlementAsset",
            "SettlementLimits",
            "SettlementQuote",
            "basis_state",
            "fx_factor",
            "quote_is_fresh",
            "to_aggregate_unit",
        }
    ),
}
"""Only the quantum constant and typed KR1 conversion/state helpers (P4 AMENDMENT 10)."""


def _imports_of(tree: ast.Module) -> set[str]:
    """Every module a tree imports, in each spelling: ``import a.b``, ``from a.b import c`` (both
    ``a.b`` and ``a.b.c``, as ``c`` may be a submodule) and relative imports (a leading dot)."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            found.add(base)
            joint = "" if base.endswith(".") else "."
            found.update(f"{base}{joint}{alias.name}" for alias in node.names)
    return found


def _forbidden_imports(source: str) -> set[str]:
    """The project imports of ``source`` (``trader*`` or relative) outside the allowed modules."""
    project: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module in PURE_KR12_IMPORTS
            and all(
                alias.name in PURE_KR12_IMPORTS[node.module] and alias.asname is None
                for alias in node.names
            )
        ):
            continue
        tree = ast.Module(body=[node], type_ignores=[])
        project.update(name for name in _imports_of(tree) if name.startswith(("trader", ".")))
    return {
        name
        for name in project
        if name not in ALLOWED_DOMAIN_IMPORTS
        and name.rsplit(".", 1)[0] not in ALLOWED_DOMAIN_IMPORTS
    }


def test_the_import_scan_sees_every_spelling() -> None:
    source = (
        "import trader_domain.risk_sizing\n"
        "from trader_domain import risk_cash\n"
        "from . import risk_money\n"
        "from trader_domain.risk_book import BookTerms\n"
        "import decimal\n"
    )
    assert _forbidden_imports(source) == {
        "trader_domain.risk_sizing",
        "trader_domain",
        "trader_domain.risk_cash",
        ".",
        ".risk_money",
    }


def test_the_layer_never_sizes_on_the_aggregate_equity() -> None:
    """No sizing on E_agg: the module imports only the allowed project modules (none of the
    sizing, cash, money or decision modules, in any import spelling) and exposes no size or
    quantity; E_agg is a value for the aggregate caps (MV14b)."""
    assert _forbidden_imports(MODULE.read_text(encoding="utf-8")) == set()
    import trader_domain.risk_aggregate as layer  # noqa: PLC0415

    names = " ".join(layer.__all__).lower()
    assert "size" not in names
    assert "quantity" not in names


@pytest.mark.parametrize(
    "source",
    [
        "from trader_domain.risk_money import MONEY_QUANTUM",
        "from trader_domain.settlement import to_aggregate_unit, FxRole",
    ],
)
def test_kr12_only_allows_the_exact_pure_named_imports(source: str) -> None:
    assert _forbidden_imports(source) == set()


@pytest.mark.parametrize(
    "source",
    [
        "import trader_domain.risk_money",
        "import trader_domain.settlement",
        "from trader_domain.risk_money import MONEY_QUANTUM, cost_to_open",
        "from trader_domain.risk_money import cost_to_open",
        "from trader_domain.settlement import to_aggregate_unit, anything_else",
        "from trader_domain.settlement import *",
        "from .settlement import to_aggregate_unit",
        "from trader_domain.risk_money import MONEY_QUANTUM as cost_to_open",
        "from trader_domain.risk_money import MONEY_QUANTUM\nimport trader_domain.risk_money",
        "from trader_domain.settlement import FxRole\nimport trader_domain.settlement",
    ],
)
def test_kr12_pure_imports_never_hide_money_or_foreign_module_imports(source: str) -> None:
    assert _forbidden_imports(source)


def test_fast_position_limit_reason_code() -> None:
    assert RiskCode.LIMIT_OPEN_POSITIONS.value == "RISK.LIMIT_OPEN_POSITIONS"
