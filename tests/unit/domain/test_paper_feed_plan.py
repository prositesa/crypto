"""The paper feed subscription plan kernel (Phase 13, task BT17, slice b).

Every control here runs its subject on a concrete input and compares the actual output with a
value typed in from the BT17 design (depth@100ms and aggTrade for every symbol with a paper working
order or position; paper.feed.max_symbols 50; at most 50 params per control frame; at most 900
streams per connection). The mutants measured against this file are listed in the commit message.
"""

from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from trader.adapters.binance import stream_names
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.paper_feed_plan import (
    EMPTY_PLAN,
    MAX_SYMBOLS_CEILING,
    PER_CONNECTION_STREAM_CAP,
    STREAMS_PER_SYMBOL,
    FeedPlan,
    FeedPlanDiff,
    FeedPlanRefusal,
    PaperFeedStream,
    build_feed_plan,
    chunk_control_params,
    plan_diff,
)
from trader_domain.stream_seam import MAX_PARAMS_PER_FRAME

DEPTH = PaperFeedStream.DEPTH_100MS
AGG = PaperFeedStream.AGG_TRADE
PLAN_MAX_SYMBOLS = 50
"""``paper.feed.max_symbols`` in the BT17 plan (the key is not registered yet)."""

NONE: frozenset[str] = frozenset()


def _plan(orders: set[str], positions: set[str], cap: int = PLAN_MAX_SYMBOLS) -> FeedPlan:
    result = build_feed_plan(frozenset(orders), frozenset(positions), cap)
    assert type(result) is FeedPlan
    return result


def _symbols(count: int) -> frozenset[str]:
    return frozenset(f"S{index:03d}USDT" for index in range(count))


# --- pins ----------------------------------------------------------------------------------------


def test_per_connection_cap_equals_the_phase3_stream_cap() -> None:
    assert PER_CONNECTION_STREAM_CAP == stream_names.MAX_STREAMS_PER_CONNECTION
    assert PER_CONNECTION_STREAM_CAP == 900


def test_frame_bound_is_the_seam_bound_and_the_ceiling_fills_one_connection() -> None:
    assert MAX_PARAMS_PER_FRAME == 50
    assert STREAMS_PER_SYMBOL == 2
    assert MAX_SYMBOLS_CEILING == 450
    assert MAX_SYMBOLS_CEILING * STREAMS_PER_SYMBOL <= stream_names.MAX_STREAMS_PER_CONNECTION


def test_stream_kinds_are_closed() -> None:
    assert [kind.value for kind in PaperFeedStream] == ["depth_100ms", "agg_trade"]


@pytest.mark.parametrize(
    "symbol",
    [
        "BTCUSDT",
        "BTCUSDT_261225",
        "币安人生USDT",
        "btcusdt",
        "BTC-USDT",
        "BTC@USDT",
        "BTC USDT",
        "",
        "A" * SYMBOL_MAX_LENGTH,
        "A" * (SYMBOL_MAX_LENGTH + 1),
        "BTC/USDT",
        "1000PEPEUSDT",
    ],
)
def test_symbol_rule_matches_domain_symbol_and_stream_name_rule(symbol: str) -> None:
    try:
        stream_names._checked_symbol(symbol)
        names_ok = True
    except ValueError:
        names_ok = False
    domain_ok = symbol == symbol.upper() and bool(symbol) and len(symbol) <= SYMBOL_MAX_LENGTH
    expected = names_ok and domain_ok
    try:
        build_feed_plan(frozenset({symbol}), NONE, PLAN_MAX_SYMBOLS)
        accepted = True
    except ValueError:
        accepted = False
    assert accepted is expected


# --- the plan ------------------------------------------------------------------------------------


def test_one_order_gives_depth_and_aggtrade() -> None:
    plan = _plan({"BTCUSDT"}, set())
    assert plan.symbols == ("BTCUSDT",)
    assert plan.pairs == (("BTCUSDT", DEPTH), ("BTCUSDT", AGG))


def test_one_position_without_order_gives_both_streams() -> None:
    plan = _plan(set(), {"ETHUSDT"})
    assert plan.pairs == (("ETHUSDT", DEPTH), ("ETHUSDT", AGG))


def test_nothing_open_gives_the_empty_plan() -> None:
    assert _plan(set(), set()) == EMPTY_PLAN
    assert EMPTY_PLAN.pairs == ()


def test_symbol_with_order_and_position_appears_once() -> None:
    plan = _plan({"BTCUSDT", "ETHUSDT"}, {"BTCUSDT", "SOLUSDT"})
    assert plan.symbols == ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    assert len(plan.pairs) == 6
    assert len(set(plan.pairs)) == 6


def test_order_is_sorted_and_independent_of_input_order() -> None:
    names = ["SOLUSDT", "ADAUSDT", "XRPUSDT", "BTCUSDT", "ETHUSDT"]
    first = _plan(set(names[:3]), set(names[3:]))
    second = _plan(set(names[2:]), set(names[:3]))
    assert first == second
    assert first.symbols == ("ADAUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")
    assert first.pairs[:4] == (
        ("ADAUSDT", DEPTH),
        ("ADAUSDT", AGG),
        ("BTCUSDT", DEPTH),
        ("BTCUSDT", AGG),
    )


def test_plan_is_frozen() -> None:
    plan = _plan({"BTCUSDT"}, set())
    with pytest.raises(FrozenInstanceError):
        plan.symbols = ()  # type: ignore[misc]


@pytest.mark.parametrize(
    ("symbols", "pairs"),
    [
        (
            ("ETHUSDT", "BTCUSDT"),
            (("ETHUSDT", DEPTH), ("ETHUSDT", AGG), ("BTCUSDT", DEPTH), ("BTCUSDT", AGG)),
        ),
        (("BTCUSDT", "BTCUSDT"), (("BTCUSDT", DEPTH), ("BTCUSDT", AGG)) * 2),
        (("BTCUSDT",), (("BTCUSDT", DEPTH),)),
        (("BTCUSDT",), (("BTCUSDT", AGG), ("BTCUSDT", DEPTH))),
        (("btcusdt",), (("btcusdt", DEPTH), ("btcusdt", AGG))),
    ],
)
def test_feed_plan_refuses_inconsistent_direct_construction(
    symbols: tuple[str, ...], pairs: tuple[Any, ...]
) -> None:
    with pytest.raises(ValueError, match=r"FeedPlan|symbol"):
        FeedPlan(symbols=symbols, pairs=pairs)


def test_feed_plan_refuses_more_streams_than_one_connection() -> None:
    symbols = tuple(sorted(_symbols(MAX_SYMBOLS_CEILING + 1)))
    pairs = tuple((symbol, kind) for symbol in symbols for kind in PaperFeedStream)
    with pytest.raises(ValueError, match="more streams than one connection"):
        FeedPlan(symbols=symbols, pairs=pairs)


# --- the cap -------------------------------------------------------------------------------------


def test_at_the_cap_the_plan_holds_every_symbol() -> None:
    plan = build_feed_plan(_symbols(PLAN_MAX_SYMBOLS), NONE, PLAN_MAX_SYMBOLS)
    assert type(plan) is FeedPlan
    assert len(plan.symbols) == 50
    assert len(plan.pairs) == 100


def test_over_the_cap_is_refused_and_lists_every_symbol() -> None:
    orders = _symbols(PLAN_MAX_SYMBOLS)
    positions = frozenset({"ZZZUSDT", "S000USDT"})
    result = build_feed_plan(orders, positions, PLAN_MAX_SYMBOLS)
    assert type(result) is FeedPlanRefusal
    assert result.max_symbols == 50
    assert result.symbols == tuple(sorted(orders | positions))
    assert len(result.symbols) == 51


def test_ceiling_cap_fills_exactly_one_connection() -> None:
    plan = build_feed_plan(_symbols(MAX_SYMBOLS_CEILING), NONE, MAX_SYMBOLS_CEILING)
    assert type(plan) is FeedPlan
    assert len(plan.pairs) == 900


@pytest.mark.parametrize("cap", [0, -1, MAX_SYMBOLS_CEILING + 1, True, False, 50.0, "50", None])
def test_max_symbols_outside_domain_is_refused(cap: object) -> None:
    with pytest.raises(ValueError, match="max_symbols"):
        build_feed_plan(frozenset({"BTCUSDT"}), NONE, cap)  # type: ignore[arg-type]


@pytest.mark.parametrize("cap", [1, MAX_SYMBOLS_CEILING])
def test_max_symbols_bounds_are_accepted(cap: int) -> None:
    assert type(build_feed_plan(frozenset({"BTCUSDT"}), NONE, cap)) is FeedPlan


@pytest.mark.parametrize("inputs", [({"BTCUSDT"}, NONE), (NONE, ["BTCUSDT"]), (NONE, ("BTCUSDT",))])
def test_inputs_that_are_not_frozensets_are_refused(inputs: tuple[object, object]) -> None:
    with pytest.raises(ValueError, match="frozenset"):
        build_feed_plan(inputs[0], inputs[1], PLAN_MAX_SYMBOLS)  # type: ignore[arg-type]


def test_refusal_cannot_be_built_for_a_set_within_the_cap() -> None:
    with pytest.raises(ValueError, match="larger than max_symbols"):
        FeedPlanRefusal(max_symbols=2, symbols=("AUSDT", "BUSDT"))


# --- the diff ------------------------------------------------------------------------------------


def test_opening_the_first_order_subscribes_its_streams() -> None:
    diff = plan_diff(EMPTY_PLAN, _plan({"BTCUSDT"}, set()))
    assert diff == FeedPlanDiff(subscribe=(("BTCUSDT", DEPTH), ("BTCUSDT", AGG)), unsubscribe=())
    assert not diff.is_empty


def test_closing_the_last_position_unsubscribes_its_streams() -> None:
    before = _plan({"ETHUSDT"}, {"BTCUSDT"})
    after = _plan({"ETHUSDT"}, set())
    diff = plan_diff(before, after)
    assert diff.subscribe == ()
    assert diff.unsubscribe == (("BTCUSDT", DEPTH), ("BTCUSDT", AGG))
    assert not diff.is_empty


def test_order_closed_while_position_stays_open_changes_nothing() -> None:
    before = _plan({"BTCUSDT"}, {"BTCUSDT"})
    after = _plan(set(), {"BTCUSDT"})
    diff = plan_diff(before, after)
    assert diff == FeedPlanDiff(subscribe=(), unsubscribe=())
    assert diff.is_empty


def test_full_lifecycle_open_then_close() -> None:
    opened = _plan({"SOLUSDT"}, set())
    filled = _plan(set(), {"SOLUSDT"})
    closed = _plan(set(), set())
    assert plan_diff(EMPTY_PLAN, opened).subscribe == (("SOLUSDT", DEPTH), ("SOLUSDT", AGG))
    assert plan_diff(opened, filled).is_empty
    assert plan_diff(filled, closed).unsubscribe == (("SOLUSDT", DEPTH), ("SOLUSDT", AGG))
    assert plan_diff(filled, closed).subscribe == ()
    assert not plan_diff(filled, closed).is_empty


def test_swap_of_symbols_both_subscribes_and_unsubscribes() -> None:
    diff = plan_diff(_plan({"AUSDT", "BUSDT"}, set()), _plan({"BUSDT", "CUSDT"}, set()))
    assert diff.subscribe == (("CUSDT", DEPTH), ("CUSDT", AGG))
    assert diff.unsubscribe == (("AUSDT", DEPTH), ("AUSDT", AGG))


def test_diff_refuses_a_refusal() -> None:
    refusal = build_feed_plan(_symbols(3), NONE, 2)
    assert type(refusal) is FeedPlanRefusal
    with pytest.raises(ValueError, match="FeedPlan"):
        plan_diff(EMPTY_PLAN, refusal)  # type: ignore[arg-type]


# --- chunking ------------------------------------------------------------------------------------


def _pairs(count: int) -> tuple[tuple[str, PaperFeedStream], ...]:
    return tuple((f"S{index:03d}USDT", DEPTH) for index in range(count))


@pytest.mark.parametrize(
    ("count", "sizes"),
    [(0, []), (1, [1]), (50, [50]), (51, [50, 1]), (100, [50, 50]), (101, [50, 50, 1])],
)
def test_chunks_hold_at_most_fifty_params(count: int, sizes: list[int]) -> None:
    pairs = _pairs(count)
    frames = chunk_control_params(pairs)
    assert [len(frame) for frame in frames] == sizes
    assert tuple(pair for frame in frames for pair in frame) == pairs


def test_full_ceiling_plan_chunks_into_eighteen_frames() -> None:
    plan = build_feed_plan(_symbols(MAX_SYMBOLS_CEILING), NONE, MAX_SYMBOLS_CEILING)
    assert type(plan) is FeedPlan
    frames = chunk_control_params(plan.pairs)
    assert len(frames) == 18
    assert all(len(frame) == 50 for frame in frames)


@pytest.mark.parametrize(
    "pairs",
    [[("BTCUSDT", DEPTH)], (("BTCUSDT", "depth_100ms"),), (("BTCUSDT",),), (("btc", DEPTH),)],
)
def test_chunking_refuses_what_is_not_a_tuple_of_pairs(pairs: object) -> None:
    with pytest.raises(ValueError, match=r"chunk_control_params|symbol"):
        chunk_control_params(pairs)  # type: ignore[arg-type]
