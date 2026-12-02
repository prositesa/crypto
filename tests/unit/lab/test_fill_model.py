"""BT10 FM2 fill kernel: exact goldens, STRESS <= BASE properties and named mutant witnesses.

The BTCUSDT 2020-03-12 12:00-12:02 USD-M 1m TRADE and MARK klines are the real archive values
recorded in the P12 sim-fidelity probe (contract low 6000.00, mark low 6019.62827476). Every
other bar here (11:59, 12:03 and all of the small-price series) is SYNTHETIC test data only.
Expected prices are written out as literal decimal arithmetic, not read back from the kernel.
"""

from decimal import Decimal
from fractions import Fraction
from math import floor

import pytest

from tests.unit.lab import KEY, make_job
from trader_domain.candles import CandleKind, CandleSource, Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection, Side
from trader_domain.fill_model import (
    GTX_WOULD_TAKE,
    SAME_BAR_ORDER,
    STOP_WOULD_TRIGGER,
    AuditIdentity,
    ExecutionCosts,
    FillPolicy,
    FillResult,
    Liquidity,
    Listing,
    MarketableOrder,
    OrderKind,
    Protection,
    RestingOrder,
    SameBarEvent,
    TriggerKind,
    contract_equivalent_stop,
    fill_audit_record,
    lowest_tier,
    marketable_entry_t0,
    marketable_entry_t1,
    protect_position_t0,
    resting_limit_t0,
    same_bar_sorted,
    tier_requirement,
)
from trader_domain.lab_records import FillAuditRecord, parse_record
from trader_domain.lab_vocab import DataTier, LabLabel
from trader_domain.latency_model import Profile, WritePath, planned_budget
from trader_domain.replay_events import AggTradePrint, CandleData
from trader_domain.venues import InstrumentKey

D = Decimal
MIN_MS = 60_000
T1200 = 1_584_014_400_000  # 2020-03-12 12:00:00 UTC in ms
LISTED = Listing(onboard_ns=0, delist_ns=None)
COSTS = ExecutionCosts(half_spread_bps=D(1), walk_bps=D(2), drift_bps=D(1))  # 4 bps BASE
POLICY = FillPolicy(
    max_participation=D("0.10"),
    through_ticks_base=1,
    through_ticks_stress=2,
    base=planned_budget(version="latency-v1", profile=Profile.BASE, path=WritePath.FRESH),
    stress=planned_budget(version="latency-v1", profile=Profile.STRESS, path=WritePath.FRESH),
)


def _ns(ms: int) -> int:
    return ms * NS_PER_MS


def _bar(
    kind: CandleKind,
    open_ms: int,
    ohlc: tuple[str, str, str, str],
    *,
    trades: int = 100,
    volume: str = "10",
    quote: str = "1000000",
    symbol: str = "BTCUSDT",
) -> CandleData:
    o, h, low, c = (D(x) for x in ohlc)
    is_mark = kind is CandleKind.MARK
    return CandleData(
        symbol=symbol,
        timeframe=Timeframe.M1,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=open_ms + MIN_MS - 1,
        open=o,
        high=h,
        low=low,
        close=c,
        volume=D(0) if is_mark else D(volume),
        quote_volume=D(0) if is_mark else D(quote),
        trades=trades,
        taker_buy_volume=D(0),
        taker_buy_quote_volume=D(0),
        closed=True,
    )


def _trade(open_ms: int, ohlc: tuple[str, str, str, str], **kw: object) -> CandleData:
    return _bar(CandleKind.TRADE, open_ms, ohlc, **kw)  # type: ignore[arg-type]


def _mark(open_ms: int, ohlc: tuple[str, str, str, str]) -> CandleData:
    return _bar(CandleKind.MARK, open_ms, ohlc, trades=60)


# --- BTCUSDT 2020-03-12: 11:59 and 12:03 SYNTHETIC, 12:00-12:02 real archive values ---
BTC_TRADES = (
    _trade(T1200 - MIN_MS, ("6050.00", "6060.00", "6040.00", "6046.40"), quote="3000000"),
    CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=T1200,
        close_time_ms=T1200 + 59_999,
        open=D("6046.39"),
        high=D("6050.00"),
        low=D("6000.00"),
        close=D("6006.37"),
        volume=D("653.078"),
        quote_volume=D("3931578.02895"),
        trades=1714,
        taker_buy_volume=D("278.391"),
        taker_buy_quote_volume=D("1676293.46880"),
        closed=True,
    ),
    CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=T1200 + MIN_MS,
        close_time_ms=T1200 + MIN_MS + 59_999,
        open=D("6009.67"),
        high=D("6046.76"),
        low=D("6003.83"),
        close=D("6046.40"),
        volume=D("520.053"),
        quote_volume=D("3133809.89453"),
        trades=1730,
        taker_buy_volume=D("360.566"),
        taker_buy_quote_volume=D("2173229.21341"),
        closed=True,
    ),
    CandleData(
        symbol="BTCUSDT",
        timeframe=Timeframe.M1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=T1200 + 2 * MIN_MS,
        close_time_ms=T1200 + 2 * MIN_MS + 59_999,
        open=D("6040.88"),
        high=D("6167.69"),
        low=D("6036.02"),
        close=D("6126.18"),
        volume=D("1767.471"),
        quote_volume=D("10796308.74089"),
        trades=3003,
        taker_buy_volume=D("1136.194"),
        taker_buy_quote_volume=D("6939579.69768"),
        closed=True,
    ),
    _trade(T1200 + 3 * MIN_MS, ("6126.00", "6140.00", "6110.00", "6130.00"), quote="3000000"),
)
BTC_MARKS = (
    _mark(T1200 - MIN_MS, ("6051.00", "6061.00", "6042.00", "6048.00")),
    _mark(T1200, ("6048.04784182", "6059.32413872", "6019.62827476", "6032.32154468")),
    _mark(T1200 + MIN_MS, ("6024.52158993", "6052.63786438", "6024.52158993", "6052.03190423")),
    _mark(T1200 + 2 * MIN_MS, ("6051.87869380", "6133.56234848", "6051.87869380", "6125.85896327")),
    _mark(T1200 + 3 * MIN_MS, ("6125.50", "6139.00", "6111.00", "6129.00")),
)


def _protect(
    protection: Protection,
    *,
    trades: tuple[CandleData, ...] = BTC_TRADES,
    marks: tuple[CandleData, ...] = BTC_MARKS,
) -> FillResult:
    return protect_position_t0(
        protection, trades=trades, marks=marks, listing=LISTED, costs=COSTS, policy=POLICY
    )


def _long_stop(stop: str, fill_ms: int, take_profit: str | None = None) -> Protection:
    return Protection(
        direction=PositionDirection.LONG,
        quantity=D("0.5"),
        entry_fill_ns=_ns(fill_ms),
        stop_price=D(stop),
        take_profit=None if take_profit is None else D(take_profit),
        tick_size=D("0.01"),
    )


# ---------------------------------------------------------------- stops (mark trigger) ---


def test_btc_2020_03_12_stop_at_6010_does_not_trigger_on_mark_low_6019_63() -> None:
    """Contract low 6000.00 is through 6010; the MARK low 6019.63 is not: no trigger."""
    result = _protect(_long_stop("6010.00", T1200 - MIN_MS + 10_000))
    assert BTC_TRADES[1].low == D("6000.00") < D("6010.00") < BTC_MARKS[1].low
    for outcome in (result.base, result.stress):
        assert outcome.status == "OPEN"
        assert outcome.fills == ()
        assert outcome.order_kind is OrderKind.STOP_MARKET


def test_btc_2020_03_12_mark_stop_at_6020_fills_at_contract_equivalent_level() -> None:
    result = _protect(_long_stop("6020.00", T1200 - MIN_MS + 10_000))
    # S_c = 6020 x 6046.40 / 6048.00 = 6018.4074..., floored to the 0.01 tick for a sell stop.
    s_c = D(floor(Fraction("6020") * Fraction("6046.40") / Fraction("6048.00") / Fraction("0.01")))
    assert s_c * D("0.01") == D("6018.40")
    base, stress = result.base.fills[0], result.stress.fills[0]
    assert result.base.order_kind is result.stress.order_kind is OrderKind.STOP_MARKET
    assert result.base.status == result.stress.status == "FILLED"
    assert base.reference_price == D("6018.40")  # min(S_c 6018.40, open 6046.39)
    assert base.price == D("6018.40") * D("0.9996")  # less 4 bps
    assert base.price == D("6015.992640")
    assert stress.reference_price == D("6009.67")  # worse of trigger and next-bar open
    assert stress.price == D("6009.67") * D("0.9992")
    assert base.source_event_ref == f"bar:TRADE:1m:BTCUSDT:{T1200}"
    # Exchange-side stop: bar open (after activation) plus L_algo only, no router latency.
    assert base.match_ns == _ns(T1200) + 50_000_000
    assert stress.match_ns == _ns(T1200) + 3_000_000_000
    assert result.labels == (LabLabel.ESTIMATE, LabLabel.APPROX)
    assert result.side is Side.SELL


def test_contract_equivalent_level_rounds_adversely_per_direction() -> None:
    previous = (BTC_TRADES[0], BTC_MARKS[0])
    long_level = contract_equivalent_stop(PositionDirection.LONG, D("6020"), previous, D("0.01"))
    short_level = contract_equivalent_stop(PositionDirection.SHORT, D("6020"), previous, D("0.01"))
    assert (long_level, short_level) == (D("6018.40"), D("6018.41"))
    with pytest.raises(ValueError, match="previous contract bar and its mark bar"):
        contract_equivalent_stop(
            PositionDirection.LONG, D("6020"), (BTC_MARKS[0], BTC_TRADES[0]), D("0.01")
        )


def _short_stop_6100(fill_ms: int) -> Protection:
    return Protection(
        direction=PositionDirection.SHORT,
        quantity=D("0.5"),
        entry_fill_ns=_ns(fill_ms),
        stop_price=D("6100.00"),
        take_profit=None,
        tick_size=D("0.01"),
    )


def test_immediate_trigger_inside_the_window_rejects_then_reduce_only_market() -> None:
    """Fill at 12:01:59.800; active 12:02:00.303 (BASE); the 12:02 mark is through 6100."""
    result = _protect(_short_stop_6100(T1200 + MIN_MS + 59_800))
    for outcome in (result.base, result.stress):
        assert outcome.order_kind is OrderKind.REDUCE_ONLY_MARKET
        assert STOP_WOULD_TRIGGER == -2021
        assert outcome.reject_code == -2021
        assert outcome.status == "FILLED"
        assert outcome.liquidity is Liquidity.TAKER
    base, stress = result.base.fills[0], result.stress.fills[0]
    # MARKET at active + L_dec + L_order = 12:02:00.662 -> first bar open >= it is 12:03.
    assert base.source_event_ref == f"bar:TRADE:1m:BTCUSDT:{T1200 + 3 * MIN_MS}"
    assert base.price == D("6126.00") * D("1.0004")
    assert stress.price == D("6126.00") * D("1.0008")
    assert result.side is Side.BUY


def test_stop_window_measured_from_fill_not_from_bar() -> None:
    """Earlier in 12:01 the window ends inside 12:01, so the 12:02 cross is an ordinary stop."""
    result = _protect(_short_stop_6100(T1200 + MIN_MS + 10_000))
    assert result.base.order_kind is OrderKind.STOP_MARKET
    assert result.base.reject_code is None
    level = contract_equivalent_stop(
        PositionDirection.SHORT, D("6100.00"), (BTC_TRADES[2], BTC_MARKS[2]), D("0.01")
    )
    # Buy stop: BASE max(S_c, open 6040.88) = S_c.
    assert level > D("6040.88")
    assert result.base.fills[0].reference_price == level
    assert result.base.fills[0].price == level * D("1.0004")
    assert result.stress.fills[0].reference_price == max(level, D("6126.00"))


def _small_series(
    rows: list[tuple[tuple[str, str, str, str], tuple[str, str, str, str]]],
    *,
    trades: tuple[int, ...] | None = None,
) -> tuple[tuple[CandleData, ...], tuple[CandleData, ...]]:
    """SYNTHETIC aligned 1m series from minute 0 (contract, mark) per row."""
    contract = tuple(
        _trade(i * MIN_MS, row[0], trades=100 if trades is None else trades[i], volume="1000")
        for i, row in enumerate(rows)
    )
    marks = tuple(_mark(i * MIN_MS, row[1]) for i, row in enumerate(rows))
    return contract, marks


FLAT = ("100.00", "100.50", "99.50", "100.00")


def test_gap_through_the_stop_fills_at_the_open_not_the_trigger() -> None:
    contract, marks = _small_series(
        [
            (FLAT, FLAT),
            (("90.00", "91.00", "89.00", "90.50"), ("90.10", "91.00", "89.10", "90.40")),
            (("91.00", "92.00", "90.00", "91.50"), ("91.00", "92.00", "90.00", "91.50")),
        ]
    )
    protection = _long_stop("98.00", 10_000)
    result = _protect(protection, trades=contract, marks=marks)
    base = result.base.fills[0]
    # S_c = 98 x 100/100 = 98.00, but the contract opened at 90.00: BASE min(S_c, open) = 90.00.
    assert base.reference_price == D("90.00")
    assert base.price == D("90.00") * D("0.9996")
    assert result.stress.fills[0].reference_price == D("90.00")  # next open 91.00 is better


def test_same_bar_stop_precedes_take_profit() -> None:
    both = (("100.00", "103.00", "97.00", "101.00"), ("100.00", "103.00", "97.00", "101.00"))
    contract, marks = _small_series([(FLAT, FLAT), both, (FLAT, FLAT)])
    result = _protect(
        _long_stop("98.00", 10_000, take_profit="102.00"), trades=contract, marks=marks
    )
    for outcome in (result.base, result.stress):
        assert outcome.order_kind is OrderKind.STOP_MARKET
        assert outcome.reason == "STOP"
    assert result.base.fills[0].reference_price == D("98.00")


def test_take_profit_is_rule_a_maker_at_the_limit_and_a_touch_never_fills() -> None:
    touch = (("100.00", "102.00", "99.50", "101.00"), ("100.00", "101.90", "99.50", "101.00"))
    one_through = (
        ("101.00", "102.01", "100.50", "101.50"),
        ("101.00", "102.00", "100.50", "101.50"),
    )
    two_through = (
        ("101.00", "102.02", "100.50", "101.50"),
        ("101.00", "102.00", "100.50", "101.50"),
    )
    contract, marks = _small_series([(FLAT, FLAT), touch, one_through, two_through])
    result = _protect(
        _long_stop("98.00", 10_000, take_profit="102.00"), trades=contract, marks=marks
    )
    assert result.base.order_kind is OrderKind.TAKE_PROFIT
    assert result.base.liquidity is Liquidity.MAKER
    assert result.base.fills[0].source_event_ref == f"bar:TRADE:1m:BTCUSDT:{2 * MIN_MS}"
    assert result.base.fills[0].price == D("102.00")
    assert result.stress.fills[0].source_event_ref == f"bar:TRADE:1m:BTCUSDT:{3 * MIN_MS}"


def test_partial_take_profit_then_stop_audits_each_fill_with_its_own_leg() -> None:
    """A maker take-profit fill kept under a later stop outcome keeps TAKE_PROFIT/MAKER."""
    one_through = (
        ("101.00", "102.01", "100.50", "101.50"),
        ("101.00", "102.00", "100.50", "101.50"),
    )
    crossed = (("99.00", "99.50", "97.00", "97.50"), ("99.00", "99.50", "97.00", "97.50"))
    contract, marks = _small_series([(FLAT, FLAT), one_through, crossed, (FLAT, FLAT)])
    protection = Protection(
        direction=PositionDirection.LONG,
        quantity=D("500"),
        entry_fill_ns=_ns(10_000),
        stop_price=D("98.00"),
        take_profit=D("102.00"),
        tick_size=D("0.01"),
    )
    result = _protect(protection, trades=contract, marks=marks)
    assert result.base.status == "FILLED"
    assert result.base.order_kind is OrderKind.STOP_MARKET
    target, stop = result.base.fills
    # Rule A BASE: one tick through 102.00 fills 0.10 x volume 1000 = 100 at the limit.
    assert (target.price, target.quantity) == (D("102.00"), D("100.00"))
    assert (target.order_kind, target.liquidity) == (OrderKind.TAKE_PROFIT, Liquidity.MAKER)
    assert target.source_event_ref == f"bar:TRADE:1m:BTCUSDT:{MIN_MS}"
    # The rest stops at min(S_c 98.00, open 99.00) less 4 bps.
    assert (stop.price, stop.quantity) == (D("98.00") * D("0.9996"), D("400.00"))
    assert stop.price == D("97.960800")
    assert (stop.order_kind, stop.liquidity) == (OrderKind.STOP_MARKET, Liquidity.TAKER)
    assert stop.source_event_ref == f"bar:TRADE:1m:BTCUSDT:{2 * MIN_MS}"
    # STRESS needs two ticks through: no take-profit, the whole quantity stops.
    (stress,) = result.stress.fills
    assert (stress.order_kind, stress.liquidity) == (OrderKind.STOP_MARKET, Liquidity.TAKER)
    assert stress.quantity == D("500")
    job = make_job()
    identity = AuditIdentity(
        key=KEY,
        context=job.context,
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        trade_ref="trade-1",
        order_ref="order-1",
    )
    paths = [
        fill_audit_record(result, Profile.BASE, i, identity=identity, sequence=i).fill_path
        for i in (0, 1)
    ]
    assert paths == ["FM2/T0/TAKE_PROFIT/BASE/MAKER", "FM2/T0/STOP_MARKET/BASE/TAKER"]


def test_stop_on_dead_bar_fills_at_the_next_live_open() -> None:
    contract, marks = _small_series(
        [
            (FLAT, FLAT),
            (("99.00", "99.00", "99.00", "99.00"), ("99.00", "99.20", "97.00", "97.50")),
            (("97.00", "97.50", "96.50", "97.20"), ("97.00", "97.50", "96.50", "97.20")),
            (FLAT, FLAT),
        ],
        trades=(100, 0, 100, 100),
    )
    result = _protect(_long_stop("98.00", 10_000), trades=contract, marks=marks)
    assert result.base.fills[0].reference_price == D("97.00")
    assert result.base.fills[0].source_event_ref == f"bar:TRADE:1m:BTCUSDT:{2 * MIN_MS}"


# ---------------------------------------------------------------- marketable entries ---


def _entry(side: Side, decision_ms: int, quantity: str = "0.5") -> FillResult:
    return marketable_entry_t0(
        MarketableOrder(
            side=side,
            quantity=D(quantity),
            decision_ns=_ns(decision_ms),
            decision_price=D("6006.37"),
        ),
        trades=BTC_TRADES,
        listing=LISTED,
        costs=COSTS,
        policy=POLICY,
    )


def test_t0_entry_takes_first_bar_open_after_decision_plus_latency_never_decision_price() -> None:
    # Decision 12:00:59.900; BASE t_m 12:01:00.259 -> 12:02 bar open 6040.88.
    result = _entry(Side.BUY, T1200 + 59_900)
    base, stress = result.base.fills[0], result.stress.fills[0]
    assert result.decision_price == D("6006.37")
    assert base.reference_price == D("6040.88")
    assert base.price == D("6040.88") * D("1.0004") == D("6043.296352")
    assert stress.price == D("6040.88") * D("1.0008")
    assert base.match_ns == _ns(T1200 + 2 * MIN_MS)
    assert base.price != result.decision_price
    assert not base.low_liquidity
    assert result.tier is DataTier.T0
    assert result.base.liquidity is Liquidity.TAKER


def test_t0_stress_latency_can_move_to_a_later_bar_and_takes_the_worse_level() -> None:
    # BASE t_m 12:00:59.859 -> 12:01 open 6009.67; STRESS t_m 12:01:00.450 -> 12:02 open.
    buy = _entry(Side.BUY, T1200 + 59_500)
    assert buy.base.fills[0].reference_price == D("6009.67")
    assert buy.stress.fills[0].reference_price == D("6040.88")
    sell = _entry(Side.SELL, T1200 + 59_500)
    # A SELL's worse level is the lower one: STRESS keeps 6009.67.
    assert sell.stress.fills[0].reference_price == D("6009.67")
    assert sell.stress.fills[0].price == D("6009.67") * D("0.9992")


def test_t0_low_liquidity_above_max_participation_is_costed_at_stress() -> None:
    # 100 x 6009.67 = 600967 > 0.10 x 3133809.89453.
    result = _entry(Side.BUY, T1200 + 59_500, quantity="100")
    base = result.base.fills[0]
    assert base.low_liquidity
    assert base.price == D("6009.67") * D("1.0008")


def test_t0_entry_never_on_dead_bar_after_delist_or_before_onboard() -> None:
    dead = (_trade(0, FLAT), _trade(MIN_MS, FLAT, trades=0))
    order = MarketableOrder(
        side=Side.BUY, quantity=D(1), decision_ns=_ns(59_000), decision_price=D(100)
    )
    result = marketable_entry_t0(order, trades=dead, listing=LISTED, costs=COSTS, policy=POLICY)
    assert (result.base.status, result.base.reason) == ("EXPIRED", "NO_TRADES")
    live = (_trade(0, FLAT), _trade(MIN_MS, FLAT))
    delisted = Listing(onboard_ns=0, delist_ns=_ns(MIN_MS))
    result = marketable_entry_t0(order, trades=live, listing=delisted, costs=COSTS, policy=POLICY)
    assert (result.base.status, result.base.reason) == ("REJECTED", "AFTER_DELIST")
    early = Listing(onboard_ns=_ns(10 * MIN_MS), delist_ns=None)
    result = marketable_entry_t0(order, trades=live, listing=early, costs=COSTS, policy=POLICY)
    assert (result.base.status, result.base.reason) == ("REJECTED", "BEFORE_ONBOARD")
    missing = marketable_entry_t0(
        order, trades=(_trade(0, FLAT),), listing=LISTED, costs=COSTS, policy=POLICY
    )
    assert (missing.base.status, missing.base.reason) == ("EXPIRED", "NO_BAR")


def _print(ms: int, price: str, *, buyer_maker: bool, trade_id: str) -> AggTradePrint:
    return AggTradePrint(
        exchange_ns=_ns(ms),
        available_ns=_ns(ms),
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id="epoch-1",
        source_ref="synthetic-agg",
        seq=ms,
        trade_id=trade_id,
        price=D(price),
        quantity=D(1),
        buyer_maker=buyer_maker,
    )


def test_t1_first_opposite_print_in_window_plus_impact() -> None:
    """SYNTHETIC prints. BASE t_m = 0.359 s, STRESS t_m = 0.950 s."""
    prints = (
        _print(300, "100.00", buyer_maker=False, trade_id="1"),  # before t_m
        _print(400, "100.10", buyer_maker=True, trade_id="2"),  # same side as a SELL: not ours
        _print(500, "100.20", buyer_maker=False, trade_id="3"),  # BASE fill for a BUY
        _print(1_000, "100.15", buyer_maker=False, trade_id="4"),  # STRESS own print
        _print(5_000, "100.90", buyer_maker=False, trade_id="5"),  # outside both windows
    )
    order = MarketableOrder(side=Side.BUY, quantity=D(1), decision_ns=0, decision_price=D("99.90"))
    result = marketable_entry_t1(
        order,
        prints=prints,
        trades=(_trade(0, ("100.00", "101.00", "99.00", "100.50")),),
        listing=LISTED,
        impact_bps=D(5),
        policy=POLICY,
    )
    assert result.tier is DataTier.T1
    assert result.base.fills[0].source_event_ref == "agg:BTCUSDT:3"
    assert result.base.fills[0].price == D("100.20") * D("1.0005")
    # STRESS: its own print 100.15, worse-of with BASE 100.20, doubled impact.
    assert result.stress.fills[0].reference_price == D("100.20")
    assert result.stress.fills[0].price == D("100.20") * D("1.0010")
    late = MarketableOrder(
        side=Side.BUY, quantity=D(1), decision_ns=_ns(1_700), decision_price=D(100)
    )
    expired = marketable_entry_t1(
        late,
        prints=prints,
        trades=(_trade(0, ("100.00", "101.00", "99.00", "100.50")),),
        listing=LISTED,
        impact_bps=D(5),
        policy=POLICY,
    )
    assert (expired.base.status, expired.base.reason) == ("EXPIRED", "NO_PRINT")


# ---------------------------------------------------------------- queue Rule A ---


def _rest(
    lows: tuple[str, ...], *, quantity: str = "0.5", touch: str = "100.50", post_only: bool = True
) -> FillResult:
    bars = tuple(
        _trade(i * MIN_MS, ("100.20", "100.40", low, "100.20"), volume="10")
        for i, low in enumerate(lows)
    )
    order = RestingOrder(
        side=Side.BUY,
        quantity=D(quantity),
        limit_price=D("100.00"),
        tick_size=D("0.01"),
        post_only=post_only,
        opposite_touch=D(touch),
        place_ns=0,
        cancel_ns=None,
    )
    return resting_limit_t0(order, trades=bars, listing=LISTED, policy=POLICY)


def test_rule_a_touch_never_fills_one_tick_through_fills_base_two_ticks_stress() -> None:
    result = _rest(("100.20", "100.00", "99.99", "99.98"))
    base, stress = result.base.fills, result.stress.fills
    assert result.base.status == result.stress.status == "FILLED"
    assert result.base.liquidity is Liquidity.MAKER
    assert result.base.order_kind is OrderKind.GTX_LIMIT
    assert [f.source_event_ref for f in base] == [f"bar:TRADE:1m:BTCUSDT:{2 * MIN_MS}"]
    assert [f.source_event_ref for f in stress] == [f"bar:TRADE:1m:BTCUSDT:{3 * MIN_MS}"]
    assert base[0].price == stress[0].price == D("100.00")
    assert base[0].quantity == D("0.5")  # FULL fill at the limit


def test_rule_a_touch_only_stays_open() -> None:
    result = _rest(("100.00", "100.00"))
    assert result.base.status == "OPEN"
    assert result.base.fills == ()


def test_rule_a_participation_caps_each_bar() -> None:
    # Bar 0 opened before activation (place 0 + L_order); bars 1-3 fill at most 0.10 x 10.
    result = _rest(("99.50", "99.50", "99.50", "99.50"), quantity="2.5")
    assert [f.quantity for f in result.base.fills] == [D("1.00"), D("1.00"), D("0.50")]
    assert result.base.status == "FILLED"


def test_gtx_crossing_order_is_a_terminal_minus_5022_reject() -> None:
    result = _rest(("99.00",), touch="100.00")
    for outcome in (result.base, result.stress):
        assert (outcome.status, outcome.reject_code) == ("REJECTED", GTX_WOULD_TAKE)
        assert GTX_WOULD_TAKE == -5022
        assert outcome.fills == ()
    with pytest.raises(ValueError, match="crossing plain LIMIT"):
        _rest(("99.00",), touch="100.00", post_only=False)


def _cancel_case(cancel_ms: int) -> FillResult:
    bars = tuple(_trade(i * MIN_MS, ("100.20", "100.40", "99.00", "100.20")) for i in range(3))
    order = RestingOrder(
        side=Side.BUY,
        quantity=D("0.5"),
        limit_price=D("100.00"),
        tick_size=D("0.01"),
        post_only=True,
        opposite_touch=D("100.50"),
        place_ns=_ns(MIN_MS - 600),
        cancel_ns=_ns(cancel_ms),
    )
    return resting_limit_t0(order, trades=bars, listing=LISTED, policy=POLICY)


def test_cancel_takes_l_order_to_act() -> None:
    # Placed 59.400 s: BASE active 59.754 s, STRESS active 60.300 s (after bar 1 opens).
    # Cancel decided 119.700 s acts at 120.054 s (BASE): bar 1 [60 s, 120 s) still counts.
    late = _cancel_case(2 * MIN_MS - 300)
    assert late.base.status == "FILLED"
    assert late.base.fills[0].source_event_ref == f"bar:TRADE:1m:BTCUSDT:{MIN_MS}"
    assert late.base.fills[0].match_ns == _ns(MIN_MS)
    # STRESS: bar 1 opened before activation; the cancel acts at 120.600 s, before bar 2 ends.
    assert late.stress.status == "EXPIRED"
    # Cancel decided 119.500 s acts at 119.854 s (BASE): bar 1 is no longer whole.
    early = _cancel_case(2 * MIN_MS - 500)
    assert early.base.status == "EXPIRED"
    assert early.base.fills == ()


# ---------------------------------------------------------------- properties ---


def test_stress_pnl_never_exceeds_base_pnl() -> None:
    closed = 0
    for offset_ms in (0, 100, 59_000, 59_500, 59_700, 59_900):
        entry = _entry(Side.BUY, T1200 - MIN_MS + offset_ms)
        base_entry, stress_entry = entry.base.fills[0], entry.stress.fills[0]
        assert stress_entry.price >= base_entry.price
        for stop in ("6020.00", "6024.00", "6030.00", "6045.00"):
            exits = _protect(_long_stop(stop, base_entry.match_ns // NS_PER_MS))
            if exits.base.status == exits.stress.status == "FILLED":
                closed += 1
                base_exit, stress_exit = exits.base.fills[0], exits.stress.fills[0]
                assert stress_exit.price <= base_exit.price
                assert stress_exit.price - stress_entry.price <= base_exit.price - base_entry.price
    assert closed >= 16


def test_stress_rejects_at_least_whenever_base_rejects() -> None:
    for fill_ms in range(T1200 + MIN_MS + 58_000, T1200 + 2 * MIN_MS, 100):
        result = _protect(_short_stop_6100(fill_ms))
        if result.base.reject_code is not None:
            assert result.stress.reject_code == STOP_WOULD_TRIGGER


# ---------------------------------------------------------------- tiers / order / audit ---


def test_trigger_kind_tier_table() -> None:
    bar = 60 * 1_000_000_000
    hour = 60 * bar
    cases = [
        ((TriggerKind.BAR_CLOSE, 15 * bar, False, False), (DataTier.T0, DataTier.T0)),
        ((TriggerKind.INTRABAR_CROSS, hour - 1, False, False), (DataTier.T0, DataTier.T1)),
        ((TriggerKind.INTRABAR_CROSS, hour, False, False), (DataTier.T0, DataTier.T0)),
        ((TriggerKind.SUB_MINUTE, hour, False, False), (DataTier.T1, DataTier.T1)),
        ((TriggerKind.SUB_MINUTE, hour, False, True), (DataTier.T1, DataTier.T2)),
        ((TriggerKind.BAR_CLOSE, hour, True, False), (DataTier.T1, DataTier.T1)),
    ]
    for (kind, hold, maker, book), expected in cases:
        got = tier_requirement(
            kind, median_hold_ns=hold, bar_ns=bar, maker_entry=maker, reads_book=book
        )
        assert (got.screening, got.gate) == expected
    with pytest.raises(ValueError, match="no plan tier row"):
        tier_requirement(
            TriggerKind.BAR_CLOSE,
            median_hold_ns=14 * bar,
            bar_ns=bar,
            maker_entry=False,
            reads_book=False,
        )
    assert lowest_tier((DataTier.T2, DataTier.T0, DataTier.T1)) is DataTier.T0


def test_same_bar_order() -> None:
    assert SAME_BAR_ORDER == (
        SameBarEvent.FUNDING,
        SameBarEvent.LIQUIDATION,
        SameBarEvent.STOP,
        SameBarEvent.TAKE_PROFIT,
        SameBarEvent.RESTING_ENTRY,
    )
    shuffled = (SameBarEvent.RESTING_ENTRY, SameBarEvent.TAKE_PROFIT, SameBarEvent.STOP)
    assert same_bar_sorted(shuffled) == tuple(reversed(shuffled))


def test_policy_is_explicit_and_validated() -> None:
    with pytest.raises(ValueError, match="through ticks"):
        FillPolicy(
            max_participation=D("0.10"),
            through_ticks_base=2,
            through_ticks_stress=1,
            base=POLICY.base,
            stress=POLICY.stress,
        )
    with pytest.raises(ValueError, match="BASE and the STRESS"):
        FillPolicy(
            max_participation=D("0.10"),
            through_ticks_base=1,
            through_ticks_stress=2,
            base=POLICY.stress,
            stress=POLICY.base,
        )
    with pytest.raises(TypeError, match="native Decimal"):
        FillPolicy(
            max_participation=0.1,  # type: ignore[arg-type]
            through_ticks_base=1,
            through_ticks_stress=2,
            base=POLICY.base,
            stress=POLICY.stress,
        )


def test_fill_audit_record_matches_lab_records_contract() -> None:
    job = make_job()
    result = _entry(Side.BUY, T1200 + 59_900)
    identity = AuditIdentity(
        key=KEY,
        context=job.context,
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        trade_ref="trade-1",
        order_ref="order-1",
    )
    record = fill_audit_record(result, Profile.STRESS, 0, identity=identity, sequence=3)
    assert type(record) is FillAuditRecord
    assert record.fill_path == "FM2/T0/MARKETABLE/STRESS/TAKER"
    assert record.price == D("6040.88") * D("1.0008")
    assert record.match_ns == _ns(T1200 + 2 * MIN_MS)
    assert parse_record(record.canonical_bytes()) == record
    record.require_job(job)
