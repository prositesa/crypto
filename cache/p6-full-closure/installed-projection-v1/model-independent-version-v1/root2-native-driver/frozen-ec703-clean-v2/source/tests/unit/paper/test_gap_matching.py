"""Independent public OHLC expectations; no feed, book or financial-root authority."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import cast

import pytest

from tests.unit.paper import order, profile
from tests.unit.sim import NOW, frame
from tests.unit.sim import profile as sim_profile
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.mark_price_klines import MarkPriceBar
from trader_domain.market_models import KlineBar
from trader_domain.paper_gap import (
    PaperGapBar,
    PaperGapHistory,
    PaperGapHistoryUnavailableError,
    PaperGapRange,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import CoreFill
from trader_domain.venue_gap import GapFundingPrint, GapReplayCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    RespType,
    StpMode,
    VenueCapabilities,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_profile import VenueProfile

D = Decimal
OPEN_MS = NOW // NS_PER_MS
MINUTE = 60_000 * NS_PER_MS


def engine(*, collateral: str = "10000", latency_ns: int = 0) -> tuple[GapReplayCore, ManualClock]:
    p = VenueProfile.model_validate({**dict(profile()), "latency_ns": latency_ns}, strict=True)
    clock = ManualClock(NOW)
    return (
        GapReplayCore(p, clock, wallet=D(100000), isolated_collateral=D(collateral), leverage=10),
        clock,
    )


def bars(
    core: GapReplayCore,
    *,
    ohlc: tuple[str, str, str, str] = ("100", "105", "95", "100"),
    volume: str = "10",
    mark: tuple[str, str, str, str] | None = None,
    count: int = 1,
    start: int = OPEN_MS,
) -> PaperGapHistory:
    opening, high, low, closing = ohlc
    mark_open, mark_high, mark_low, mark_close = mark or ohlc
    rows = []
    for index in range(count):
        utc_ms = start + index * 60_000
        rows.append(
            PaperGapBar(
                KlineBar(
                    open_time_ms=utc_ms,
                    close_time_ms=utc_ms + 59_999,
                    open=D(opening),
                    high=D(high),
                    low=D(low),
                    close=D(closing),
                    volume=D(volume),
                    quote_volume=D("0.00001"),
                    trades=1 if D(volume) else 0,
                    taker_buy_volume=D(0),
                    taker_buy_quote_volume=D(0),
                ),
                MarkPriceBar(
                    open_time_ms=utc_ms,
                    open=D(mark_open),
                    high=D(mark_high),
                    low=D(mark_low),
                    close=D(mark_close),
                    close_time_ms=utc_ms + 59_999,
                ),
            )
        )
    return PaperGapHistory(
        PaperGapRange(core.profile.key, start, start + count * 60_000), tuple(rows)
    )


def close_window(clock: ManualClock, history: PaperGapHistory) -> None:
    clock.advance_ns(history.window.stop_open_ms * NS_PER_MS - clock.now_utc_ns())


def position(core: GapReplayCore) -> None:
    core.observe(frame(now=core.clock.now_utc_ns(), asks=(("100", "1"),)))
    assert core.accept(order(core.profile)).executed_quantity == 1


def conditional(
    core: GapReplayCore,
    *,
    trigger: str,
    take_profit: bool = False,
    serial: int = 2,
    price_protect: bool = False,
    side: Side = Side.SELL,
) -> str:
    p = core.profile
    key = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PROTECT_STOP, 0, 0)
    value = AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=key,
        envelope=None,
        client_id=client_id(key, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
        side=side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.TAKE_PROFIT_MARKET if take_profit else AlgoType.STOP_MARKET,
        quantity=None,
        trigger_price=D(trigger),
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=False,
        close_position=True,
        price_protect=price_protect,
        callback_rate=None,
        activation_price=None,
    )
    return core.conditional(value).algo_id


def test_gap_candidate_is_a_complete_detached_clone_with_source_utc_and_no_invented_book() -> None:
    core, clock = engine()
    core.accept(order(core.profile, price="97"))
    history = bars(core, start=OPEN_MS + 60_000)
    close_window(clock, history)
    before, utc = core.export_state(), clock.now_utc_ns()
    result = core.replay_gap(history)
    assert core.export_state() == before
    assert clock.now_utc_ns() == utc
    assert result.snapshot.quantity == 1
    assert result.fills[0].price == 97
    assert result.fills[0].commission == D("0.0194")
    assert result.snapshot.wallet == D("99999.9806")
    assert result.snapshot.frame is not None
    assert result.snapshot.frame.bids == result.snapshot.frame.asks == ()
    assert result.snapshot.budget == ()
    assert result.snapshot.last_time_ns == NOW + 2 * MINUTE
    assert result.actual_processed_cut_ns == NOW
    assert result.window.start_open_ms == OPEN_MS + 60_000
    assert result.history_coverage == "REQUESTED_WHOLE_BARS_ONLY"
    assert len(result.provenance) == len(result.fills) == 1
    source = result.provenance[0]
    assert (source.source_open_ms, source.source_close_ms) == (OPEN_MS + 60_000, OPEN_MS + 119_999)
    assert source.modeled_utc_ns == result.fills[0].utc_ns
    assert NOW + MINUTE <= source.modeled_utc_ns < NOW + 2 * MINUTE
    assert source.model == "OHLC_ADVERSE"
    assert source.observed_trade_utc_ns is None
    assert result.funding_coverage == "SUPPLIED_ALIGNED_PRINTS_ONLY"
    assert all(fill.gap_replay for fill in result.fills)


def test_stop_wins_adverse_bar_even_when_take_profit_was_inserted_first() -> None:
    core, clock = engine()
    position(core)
    tp = conditional(core, trigger="104", take_profit=True, serial=2)
    stop = conditional(core, trigger="96", serial=3)
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    algos = {row.algo_id: row for row in result.snapshot.algos}
    assert algos[stop].status is AlgoStatus.TRIGGERED
    assert algos[tp].status is AlgoStatus.EXPIRED
    assert result.snapshot.quantity == 0
    assert len(result.fills) == 1
    assert result.fills[0].price == 95
    assert result.fills[0].realized_pnl == -5
    assert result.fills[0].gap_replay
    assert not result.fills[0].liquidation


def test_entry_fill_is_followed_by_its_stop_in_the_same_closed_bar() -> None:
    core, clock = engine()
    core.accept(order(core.profile, price="97"))
    stop = conditional(core, trigger="96")
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert [fill.price for fill in result.fills] == [D(97), D(95)]
    assert [fill.quantity for fill in result.fills] == [D(1), D(1)]
    assert result.snapshot.quantity == 0
    assert (
        next(row for row in result.snapshot.algos if row.algo_id == stop).child_order_id is not None
    )
    assert all(fill.gap_replay for fill in result.fills)


def test_gap_beyond_stop_executes_at_contract_open_instead_of_trigger_or_old_book() -> None:
    core, clock = engine()
    position(core)
    conditional(core, trigger="96")
    history = bars(core, ohlc=("90", "92", "89", "91"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert len(result.fills) == 1
    assert result.fills[0].price == 90
    assert result.provenance[0].contract_reference == "OPEN"
    assert result.snapshot.quantity == 0


@pytest.mark.parametrize(("stop_price", "liquidates"), [("90", False), ("70", True)])
def test_liquidation_precedes_stop_only_when_its_mark_threshold_is_crossed_first(
    stop_price: str, liquidates: bool
) -> None:
    core, clock = engine(collateral="20")
    position(core)
    conditional(core, trigger=stop_price)
    history = bars(core, ohlc=("100", "105", "60", "100"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert len(result.fills) == 1
    assert result.fills[0].liquidation is liquidates
    assert result.fills[0].gap_replay
    assert result.snapshot.quantity == 0
    if liquidates:
        assert D(70) < result.fills[0].price < D(90)
        assert result.fills[0].liquidation_reason == "SYNTHETIC_COMPUTED_BOUNDARY"
    else:
        assert result.fills[0].price == 60


def test_contract_volume_is_one_aggregate_budget_across_orders_sides_and_ohlc_phases() -> None:
    core, clock = engine()
    core.accept(order(core.profile, serial=1, price="100"))
    core.accept(order(core.profile, serial=2, price="100"))
    core.accept(order(core.profile, serial=3, price="101", side=Side.SELL))
    history = bars(core, volume="1.5")
    close_window(clock, history)
    result = core.replay_gap(history)
    assert sum((fill.quantity for fill in result.fills), D(0)) == D("1.5")
    assert [row.executed_quantity for row in result.snapshot.orders] == [D(1), D("0.5"), D(0)]
    assert result.snapshot.quantity == D("1.5")


def test_zero_volume_never_becomes_mark_volume_or_a_synthetic_book() -> None:
    core, clock = engine()
    core.accept(order(core.profile, price="100"))
    history = bars(core, ohlc=("100", "100", "100", "100"), volume="0")
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills == ()
    assert result.provenance == ()
    assert result.snapshot.quantity == 0
    assert result.snapshot.orders[0].executed_quantity == 0


def test_fok_refuses_partial_bar_budget_without_consuming_it_for_the_next_order() -> None:
    core, clock = engine()
    original = order(core.profile, price="100", quantity="2")
    fok = type(original).model_validate({**dict(original), "tif": TimeInForce.FOK}, strict=True)
    core.accept(fok)
    core.accept(order(core.profile, serial=2, price="100"))
    history = bars(core, volume="1")
    close_window(clock, history)
    result = core.replay_gap(history)
    first, second = result.snapshot.orders
    assert first.status is OrderStatus.REJECTED
    assert first.rejection_code == -5021
    assert first.executed_quantity == 0
    assert second.executed_quantity == 1
    assert len(result.fills) == 1


def test_reduce_only_and_gtd_refusals_remain_native_before_any_gap_fill() -> None:
    core, clock = engine()
    core.accept(order(core.profile, reduce_only=True))
    original = order(core.profile, serial=2, price="100")
    gtd = type(original).model_validate(
        {
            **dict(original),
            "tif": TimeInForce.GTD,
            "good_till_date_ms": OPEN_MS + 500,
        },
        strict=True,
    )
    core.accept(gtd)
    history = bars(core, start=OPEN_MS + 60_000)
    close_window(clock, history)
    result = core.replay_gap(history)
    ro, expired = result.snapshot.orders
    assert ro.status is OrderStatus.EXPIRED
    assert ro.expiry_reason == "REDUCE_ONLY"
    assert expired.status is OrderStatus.CANCELED
    assert expired.expiry_reason == "GTD"
    assert result.fills == ()


def test_original_order_readiness_is_respected_inside_the_source_bar() -> None:
    core, clock = engine(latency_ns=7_000_000)
    pending = core.accept(order(core.profile, price="100"))
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills[0].utc_ns == pending.ready_ns == NOW + 7_000_000
    assert result.fills[0].utc_ns < NOW + MINUTE


def test_child_latency_is_not_collapsed_to_bar_open() -> None:
    core, clock = engine(latency_ns=7_000_000)
    clock.step_utc_ns(-1_000_000_000)
    # Construct the initial native position before the replay window.
    core = GapReplayCore(
        core.profile, clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10
    )
    core.observe(frame(now=clock.now_utc_ns(), asks=(("100", "1"),)))
    pending = core.accept(order(core.profile))
    assert pending.executed_quantity == 0
    clock.advance_ns(7_000_000)
    core.advance()
    assert core.quantity == 1
    conditional(core, trigger="96")
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills[0].utc_ns == NOW + 7_000_000
    assert result.fills[0].gap_replay


def test_order_not_ready_until_after_the_bar_cannot_fill_from_its_past_extremes() -> None:
    core, clock = engine(latency_ns=2 * MINUTE)
    pending = core.accept(order(core.profile, price="100"))
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills == ()
    assert result.snapshot.orders[0].ready_ns == pending.ready_ns
    assert result.snapshot.orders[0].status is OrderStatus.NEW


def test_aligned_actual_funding_uses_its_own_mark_time_and_original_financial_math() -> None:
    core, clock = engine()
    position(core)
    history = bars(core, volume="0", ohlc=("100", "100", "100", "100"))
    close_window(clock, history)
    actual = GapFundingPrint("PUBLIC-FUNDING-UTC-1", D("0.001"), NOW, D(100))
    before = core.export_state()
    result = core.replay_gap(history, (actual,))
    assert result.fills == ()
    assert len(result.income) == 1
    income = result.income[0]
    assert (income.transaction_id, income.utc_ns, income.amount) == (
        actual.transaction_id,
        NOW,
        D("-0.1"),
    )
    assert result.snapshot.wallet == D("99999.85")
    assert result.snapshot.funding_ids == (actual.transaction_id,)
    assert core.export_state() == before


@pytest.mark.parametrize(("offset_ns", "mark"), [(1_000_000, "100"), (0, "99")])
def test_ambiguous_intrabar_funding_or_contradictory_open_mark_is_unavailable(
    offset_ns: int, mark: str
) -> None:
    core, clock = engine()
    position(core)
    history = bars(core)
    close_window(clock, history)
    before, utc = core.export_state(), clock.now_utc_ns()
    actual = GapFundingPrint("PUBLIC-UNAVAILABLE-1", D("0.001"), NOW + offset_ns, D(mark))
    with pytest.raises(PaperGapHistoryUnavailableError):
        core.replay_gap(history, (actual,))
    assert core.export_state() == before
    assert clock.now_utc_ns() == utc


def test_actual_funding_identity_is_deduplicated_against_the_complete_snapshot() -> None:
    core, clock = engine()
    position(core)
    core.funding("PUBLIC-ALREADY-BOOKED", D("0.001"), utc_ns=NOW)
    history = bars(core)
    close_window(clock, history)
    before = core.export_state()
    actual = GapFundingPrint("PUBLIC-ALREADY-BOOKED", D("0.001"), NOW, D(100))
    with pytest.raises(ValueError, match="cannot be booked twice"):
        core.replay_gap(history, (actual,))
    assert core.export_state() == before


def test_late_clone_failure_cannot_publish_any_earlier_bar_or_mutate_the_callers_clock() -> None:
    class LateFailure(GapReplayCore):
        def _replay_bar(self, bar: PaperGapBar, funding: tuple[GapFundingPrint, ...]) -> None:
            if bar.contract.open_time_ms == OPEN_MS + 60_000:
                raise RuntimeError("PUBLIC-LATE-BAR-FAULT")
            super()._replay_bar(bar, funding)

    p = profile()
    clock = ManualClock(NOW)
    core = LateFailure(p, clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10)
    core.accept(order(p, price="100"))
    history = bars(core, count=2)
    close_window(clock, history)
    before, utc = core.export_state(), clock.now_utc_ns()
    with pytest.raises(RuntimeError, match="PUBLIC-LATE-BAR-FAULT"):
        core.replay_gap(history)
    assert core.export_state() == before
    assert clock.now_utc_ns() == utc


def test_unclosed_future_history_cannot_be_used_as_observed_source() -> None:
    core, _ = engine()
    history = bars(core)
    before = core.export_state()
    with pytest.raises(PaperGapHistoryUnavailableError, match="closed gap"):
        core.replay_gap(history)
    assert core.export_state() == before


def test_nonpaper_book_is_refused_before_gap_matching() -> None:
    with pytest.raises(ValueError, match="PAPER book"):
        GapReplayCore(
            sim_profile(),
            ManualClock(NOW),
            wallet=D(100000),
            isolated_collateral=D(10000),
            leverage=10,
        )


@pytest.mark.parametrize(
    ("contract_price", "status", "code"),
    [("107", OrderStatus.EXPIRED, None), ("112", OrderStatus.REJECTED, -4131)],
)
def test_market_take_bound_and_percent_price_guards_use_actual_named_ohlc_mark(
    contract_price: str, status: OrderStatus, code: int | None
) -> None:
    core, clock = engine()
    core.accept(order(core.profile))
    history = bars(
        core,
        ohlc=(contract_price, contract_price, contract_price, contract_price),
        mark=("100", "100", "100", "100"),
    )
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills == ()
    assert result.snapshot.orders[0].status is status
    assert result.snapshot.orders[0].rejection_code == code


def test_detached_result_preserves_the_original_fill_type_and_native_provenance() -> None:
    core, clock = engine()
    core.accept(order(core.profile, price="100"))
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert type(result.fills[0]) is CoreFill
    assert result.fills[0].model_version == 1
    assert result.fills[0].calibration == "UNCALIBRATED"
    invalid = replace(result.fills[0], gap_replay=cast("bool", 1))
    consistent_order = replace(result.snapshot.orders[0], fills=(invalid,))
    with pytest.raises(ValueError, match="boolean"):
        replace(result.snapshot, fills=(invalid,), orders=(consistent_order,))


def test_gap_open_price_protect_uses_actual_paired_open_before_a_later_liquidation_crossing() -> (
    None
):
    core, clock = engine(collateral="20")
    position(core)
    stop = conditional(core, trigger="96", price_protect=True)
    history = bars(core, ohlc=("70", "72", "69", "71"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills[0].price == 70
    assert not result.fills[0].liquidation
    assert result.snapshot.quantity == 0
    assert (
        next(row for row in result.snapshot.algos if row.algo_id == stop).status
        is AlgoStatus.TRIGGERED
    )


def test_price_protect_still_refuses_an_actual_mark_contract_divergence() -> None:
    core, clock = engine()
    position(core)
    stop = conditional(core, trigger="96", price_protect=True)
    history = bars(core, ohlc=("100", "100", "100", "100"), mark=("70", "72", "69", "71"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills == ()
    assert result.snapshot.quantity == 1
    assert (
        next(row for row in result.snapshot.algos if row.algo_id == stop).status is AlgoStatus.NEW
    )


def test_inverse_kline_volume_is_integer_contracts_and_never_its_base_coin_quote_volume() -> None:
    base = sim_profile(inverse=True)
    scope = VenueScope(
        book=RiskBook.PAPER, venue_id=base.capabilities.scope.venue_id, segment=base.key.segment
    )
    caps = VenueCapabilities.model_validate(
        {**dict(base.capabilities), "scope": scope}, strict=True
    )
    p = VenueProfile.model_validate({**dict(base), "capabilities": caps}, strict=True)
    clock = ManualClock(NOW)
    core = GapReplayCore(p, clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10)
    core.accept(order(p, quantity="3", price="100"))
    history = bars(core, ohlc=("100", "100", "100", "100"), volume="2")
    close_window(clock, history)
    result = core.replay_gap(history)
    assert sum((fill.quantity for fill in result.fills), D(0)) == 2
    assert result.snapshot.quantity == 2
    assert result.fills[0].commission == D("0.001")
    assert result.snapshot.wallet == D("99999.999")


def test_short_position_takes_its_adverse_high_stop_before_the_favorable_low() -> None:
    core, clock = engine()
    core.observe(frame(now=NOW, bids=(("100", "1"),)))
    assert core.accept(order(core.profile, side=Side.SELL)).executed_quantity == 1
    tp = conditional(core, trigger="96", take_profit=True, serial=2, side=Side.BUY)
    stop = conditional(core, trigger="104", serial=3, side=Side.BUY)
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.snapshot.quantity == 0
    assert [fill.price for fill in result.fills] == [D(105)]
    assert result.fills[0].realized_pnl == -5
    assert result.fills[0].gap_replay
    algos = {row.algo_id: row for row in result.snapshot.algos}
    assert algos[stop].status is AlgoStatus.TRIGGERED
    assert algos[tp].status is AlgoStatus.EXPIRED


@pytest.mark.parametrize(
    ("quantity", "status", "code", "executed"),
    [("0.001", OrderStatus.REJECTED, -2019, "0"), ("0.1", OrderStatus.FILLED, None, "0.1")],
)
def test_market_minimum_notional_uses_actual_ohlc_reference_including_equality(
    quantity: str, status: OrderStatus, code: int | None, executed: str
) -> None:
    p = VenueProfile.model_validate({**dict(profile()), "minimum_notional": D(10)}, strict=True)
    clock = ManualClock(NOW)
    core = GapReplayCore(p, clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10)
    core.accept(order(p, quantity=quantity))
    history = bars(core, ohlc=("100", "100", "100", "100"), volume="1")
    close_window(clock, history)
    before = core.export_state()
    result = core.replay_gap(history)
    actual = result.snapshot.orders[0]
    assert actual.status is status
    assert actual.rejection_code == code
    assert actual.executed_quantity == D(executed)
    assert result.snapshot.quantity == D(executed)
    assert core.export_state() == before


def traced_stop_and_profit(
    *, latency_ns: int = 0, profit_ready_ns: int | None = None
) -> tuple[GapReplayCore, ManualClock, str, str, PaperGapHistory]:
    p = VenueProfile.model_validate({**dict(profile()), "latency_ns": latency_ns}, strict=True)
    clock = ManualClock(NOW - 1_000_000_000)
    core = GapReplayCore(p, clock, wallet=D(100000), isolated_collateral=D(10000), leverage=10)
    core.observe(frame(now=clock.now_utc_ns(), mark="104", contract="100", asks=(("100", "1"),)))
    core.accept(order(p))
    clock.advance_ns(latency_ns)
    core.advance()
    assert core.quantity == 1
    profit = core.accept(order(p, serial=2, price="103", side=Side.SELL, reduce_only=True))
    if profit_ready_ns is not None:
        # An explicit native pending record; its original readiness is retained.
        core.orders[profit.order_id] = replace(profit, ready_ns=profit_ready_ns)
    stop = conditional(core, trigger="103", serial=3)
    history = bars(core, ohlc=("104", "106", "99", "104"), mark=("102", "104", "100", "102"))
    close_window(clock, history)
    return core, clock, profit.order_id, stop, history


def test_existing_reduce_only_profit_limit_cannot_beat_a_stop_crossed_at_gap_open() -> None:
    core, _, profit_id, stop_id, history = traced_stop_and_profit()
    before = core.export_state()
    assert list(core.orders)[-1] == profit_id  # Older profit precedes the future child.
    result = core.replay_gap(history)
    stop = next(row for row in result.snapshot.algos if row.algo_id == stop_id)
    profit = next(row for row in result.snapshot.orders if row.order_id == profit_id)
    assert stop.status is AlgoStatus.TRIGGERED
    assert len(result.fills) == 1
    assert result.fills[0].order_id == stop.child_order_id
    assert result.fills[0].price == 104
    assert result.fills[0].gap_replay
    assert profit.executed_quantity == 0
    assert profit.status is OrderStatus.EXPIRED
    assert profit.expiry_reason == "REDUCE_ONLY"
    assert result.snapshot.quantity == 0
    assert core.export_state() == before


def test_deferred_profit_readiness_does_not_move_stop_child_past_its_original_latency() -> None:
    core, _, profit_id, stop_id, history = traced_stop_and_profit(
        latency_ns=7_000_000, profit_ready_ns=NOW + MINUTE - 1_000_000
    )
    result = core.replay_gap(history)
    stop = next(row for row in result.snapshot.algos if row.algo_id == stop_id)
    profit = next(row for row in result.snapshot.orders if row.order_id == profit_id)
    assert len(result.fills) == 1
    assert result.fills[0].order_id == stop.child_order_id
    assert result.fills[0].utc_ns == NOW + 7_000_000
    assert result.fills[0].price == 104
    assert profit.ready_ns == NOW + MINUTE - 1_000_000
    assert profit.executed_quantity == 0
    assert result.snapshot.quantity == 0


def test_complete_native_gtd_expiry_runs_at_postbar_cut_without_an_outside_bar_fill() -> None:
    core, clock = engine()
    original = order(core.profile, price="50")
    pending = type(original).model_validate(
        {
            **dict(original),
            "tif": TimeInForce.GTD,
            "good_till_date_ms": OPEN_MS + 500,
        },
        strict=True,
    )
    core.accept(pending)
    history = bars(core)
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.fills == ()
    assert result.snapshot.orders[0].status is OrderStatus.CANCELED
    assert result.snapshot.orders[0].expiry_reason == "GTD"
    assert result.snapshot.orders[0].updated_ns == NOW + MINUTE
    assert result.snapshot.last_time_ns == NOW + MINUTE


@pytest.mark.parametrize(("stop_price", "liquidates"), [("90", False), ("70", True)])
def test_400_digit_liquidation_coordinate_is_order_only_and_stale_flat_coordinate_is_skipped(
    stop_price: str, liquidates: bool
) -> None:
    core, clock = engine(collateral="20")
    position(core)
    assert core.profile.brackets.tiers[0].maint_margin_ratio == D("0.010")
    assert core.collateral == D("19.95")
    conditional(core, trigger=stop_price)
    history = bars(core, ohlc=("100", "105", "60", "100"))
    close_window(clock, history)
    before = core.export_state()
    result = core.replay_gap(history)
    assert len(result.fills) == 1
    fill = result.fills[0]
    assert fill.liquidation is liquidates
    assert fill.gap_replay
    assert result.snapshot.quantity == 0
    if liquidates:
        # Independent literal rational for (100 - 19.95) / (1 - .010).
        assert len(fill.price.as_tuple().digits) == 400
        assert abs(Fraction(fill.price) - Fraction(8005, 99)) < Fraction(1, 10**397)
    else:
        assert fill.price == 60
    assert result.snapshot.frame is not None
    assert result.snapshot.frame.mark_price == 100
    assert len(result.snapshot.frame.mark_price.as_tuple().digits) <= 40
    assert core.export_state() == before


def test_exact_stop_liquidation_tie_uses_the_declared_native_adverse_fallback() -> None:
    core, clock = engine(collateral="10.95")
    position(core)
    assert core.collateral == D("10.90")
    assert core.profile.brackets.tiers[0].maint_margin_ratio == D("0.010")
    stop_id = conditional(core, trigger="90")
    history = bars(core, ohlc=("100", "101", "89", "100"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert result.synthetic_policy == "OHLC_ADVERSE_V1"
    assert result.simultaneous_risk_policy == "NATIVE_LIQUIDATION_BEFORE_TRIGGER"
    assert result.fills[0].liquidation
    assert result.fills[0].price == 90
    assert result.fills[0].gap_replay
    assert result.snapshot.quantity == 0
    assert (
        next(row for row in result.snapshot.algos if row.algo_id == stop_id).status
        is AlgoStatus.CANCELED
    )


def test_derived_trailing_coordinate_never_becomes_frame_and_precedes_liquidation() -> None:
    core, clock = engine(collateral="20")
    extreme = D("100.1234567890123456789012345678901234567")
    assert len(extreme.as_tuple().digits) == 40
    coordinate = Fraction(extreme) * Fraction(999, 1000)
    assert len(str(coordinate.numerator)) == 43
    assert coordinate.denominator == 10**40
    assert coordinate > Fraction(8005, 99)
    core.observe(frame(now=NOW, mark=str(extreme), contract="100", asks=(("100", "1"),)))
    assert core.accept(order(core.profile)).executed_quantity == 1
    p = core.profile
    key = DispatchKey("ti_" + "0" * 25 + "2", DispatchPurpose.PROTECT_STOP, 0, 0)
    trailing = AlgoRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=key,
        envelope=None,
        client_id=client_id(key, ClientIdRole.STP, BookLetter.PAPER, p.key.segment, 0),
        side=Side.SELL,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        algo_type=AlgoType.TRAILING_STOP_MARKET,
        quantity=D(1),
        trigger_price=None,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=True,
        close_position=False,
        price_protect=False,
        callback_rate=D("0.1"),
        activation_price=None,
    )
    algo = core.conditional(trailing)
    history = bars(core, ohlc=("70", "72", "69", "71"))
    close_window(clock, history)
    result = core.replay_gap(history)
    assert len(result.fills) == 1
    assert not result.fills[0].liquidation
    assert result.fills[0].price == 70
    assert result.fills[0].gap_replay
    assert result.snapshot.quantity == 0
    assert (
        next(row for row in result.snapshot.algos if row.algo_id == algo.algo_id).status
        is AlgoStatus.TRIGGERED
    )


@pytest.mark.parametrize(
    ("side", "limit", "ohlc", "filled"),
    [
        pytest.param(Side.BUY, "95", ("100", "105", "95", "100"), False, id="buy-touch-at-low"),
        pytest.param(Side.BUY, "95", ("100", "105", "94.9", "100"), True, id="buy-through-low"),
        pytest.param(Side.SELL, "105", ("100", "105", "95", "100"), False, id="sell-touch-high"),
        pytest.param(Side.SELL, "105", ("100", "105.1", "95", "100"), True, id="sell-through"),
    ],
)
def test_resting_limit_needs_a_strict_cross_and_a_touch_never_fills(
    side: Side, limit: str, ohlc: tuple[str, str, str, str], filled: bool
) -> None:
    core, clock = engine()
    accepted = core.accept(order(core.profile, price=limit, side=side))
    assert accepted.executed_quantity == 0
    history = bars(core, ohlc=ohlc, start=OPEN_MS + 60_000)
    close_window(clock, history)
    result = core.replay_gap(history)
    row = next(row for row in result.snapshot.orders if row.order_id == accepted.order_id)
    # The bar OPEN (100) does not cross, so the order rests before the extreme is reached.
    assert row.resting
    if filled:
        # A resting maker fills at its own limit price, never at the source extreme.
        assert [fill.price for fill in result.fills] == [D(limit)]
        assert row.status is OrderStatus.FILLED
    else:
        assert result.fills == ()
        assert row.status is OrderStatus.NEW
        assert row.executed_quantity == 0
        assert result.snapshot.quantity == 0
