"""The paper feed subscription plan kernel (Phase 13, task BT17, slice b).

Every control here runs its subject on a concrete input and compares the actual output with a
value typed in from the BT17 design (depth@100ms and aggTrade for every symbol with a paper working
order or position; paper.feed.max_symbols 50; at most 50 params per control frame; at most 900
streams per route connection; depth rides the PUBLIC route and aggTrade the MARKET route, so every
frame carries one kind; a diff is applied UNSUBSCRIBE first against the streams the connection
already holds). Every refusal row names the message of the guard it is for, so a later, unrelated
refusal cannot make it pass. The mutants of each guard and their expected RED tests are listed in
the commit message (hand-traced; UNRUN-PENDING-LINUX).
"""

from collections import Counter
from collections.abc import Set as AbstractSet
from dataclasses import FrozenInstanceError
from typing import Any, NamedTuple

import pytest
from pydantic import TypeAdapter, ValidationError

from trader.adapters.binance import stream_names
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH, Symbol
from trader_domain.market_models import StreamHost, StreamKind
from trader_domain.paper_feed_plan import (
    EMPTY_PLAN,
    MAX_SYMBOLS_CEILING,
    PER_CONNECTION_STREAM_CAP,
    ROUTE_OF_STREAM,
    FeedControlFrame,
    FeedPlan,
    FeedPlanDiff,
    FeedPlanRefusal,
    PaperFeedStream,
    build_feed_plan,
    chunk_control_params,
    connection_frames,
    plan_diff,
)
from trader_domain.stream_seam import MAX_PARAMS_PER_FRAME, ControlMethod, StreamRoute

DEPTH = PaperFeedStream.DEPTH_100MS
AGG = PaperFeedStream.AGG_TRADE
SUB = ControlMethod.SUBSCRIBE
UNSUB = ControlMethod.UNSUBSCRIBE
PLAN_MAX_SYMBOLS = 50
"""``paper.feed.max_symbols`` in the BT17 plan (the key is not registered yet)."""

NONE: frozenset[str] = frozenset()
_DOMAIN_SYMBOL = TypeAdapter(Symbol)


class _NamedPair(NamedTuple):
    """A tuple subclass that compares equal to a real pair (it must still be refused)."""

    symbol: str
    stream: PaperFeedStream


_BTC_PAIRS = (("BTCUSDT", DEPTH), ("BTCUSDT", AGG))


def _plan(
    orders: AbstractSet[str], positions: AbstractSet[str], cap: int = PLAN_MAX_SYMBOLS
) -> FeedPlan:
    result = build_feed_plan(frozenset(orders), frozenset(positions), cap)
    assert type(result) is FeedPlan
    return result


def _symbols(count: int) -> frozenset[str]:
    return frozenset(f"S{index:03d}USDT" for index in range(count))


def _named(prefix: str, count: int) -> frozenset[str]:
    return frozenset(f"{prefix}{index:03d}USDT" for index in range(count))


def _pairs(count: int, kind: PaperFeedStream = DEPTH) -> tuple[tuple[str, PaperFeedStream], ...]:
    return tuple((f"S{index:03d}USDT", kind) for index in range(count))


def _walk(held: int, frames: tuple[FeedControlFrame, ...]) -> list[int]:
    """The stream count of the connection after each frame, applying the frames in their order."""
    count = held
    counts: list[int] = []
    for frame in frames:
        count += -len(frame.pairs) if frame.method is UNSUB else len(frame.pairs)
        counts.append(count)
    return counts


# --- pins ----------------------------------------------------------------------------------------


def test_per_connection_cap_equals_the_phase3_stream_cap() -> None:
    assert PER_CONNECTION_STREAM_CAP == stream_names.MAX_STREAMS_PER_CONNECTION
    assert PER_CONNECTION_STREAM_CAP == 900


def test_frame_bound_is_the_seam_bound_and_the_ceiling_is_counted_per_kind() -> None:
    assert MAX_PARAMS_PER_FRAME == 50
    assert MAX_SYMBOLS_CEILING == 900
    assert MAX_SYMBOLS_CEILING == stream_names.MAX_STREAMS_PER_CONNECTION


def test_stream_kinds_are_closed() -> None:
    assert [kind.value for kind in PaperFeedStream] == ["depth_100ms", "agg_trade"]


def test_depth_rides_the_public_route_of_the_phase3_table() -> None:
    name = stream_names.BinanceStreamCatalog().build_depth("BTCUSDT", 100)
    assert name == "btcusdt@depth@100ms"
    assert stream_names.kind_of(name) is StreamKind.DEPTH
    for host in StreamHost:
        assert stream_names.STREAM_ROUTES[host][StreamKind.DEPTH] is StreamRoute.PUBLIC
        assert ROUTE_OF_STREAM[DEPTH] is stream_names.STREAM_ROUTES[host][StreamKind.DEPTH]


def test_agg_trade_rides_the_market_route_of_the_plan() -> None:
    landed = stream_names.kind_of("btcusdt@aggTrade")
    expected = (
        StreamRoute.MARKET
        if landed is None  # H-8 not landed yet: the BT17 plan (Files, H-8) names the MARKET route
        else stream_names.STREAM_ROUTES[StreamHost.FSTREAM][landed]
    )
    assert ROUTE_OF_STREAM[AGG] is expected
    assert ROUTE_OF_STREAM[AGG] is StreamRoute.MARKET


def test_each_kind_rides_its_own_route_connection() -> None:
    assert set(ROUTE_OF_STREAM) == set(PaperFeedStream)
    assert len(set(ROUTE_OF_STREAM.values())) == len(PaperFeedStream)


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
    try:
        _DOMAIN_SYMBOL.validate_python(symbol, strict=True)
        domain_ok = True
    except ValidationError:
        domain_ok = False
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
    ("symbols", "pairs", "message"),
    [
        (
            ("ETHUSDT", "BTCUSDT"),
            (("ETHUSDT", DEPTH), ("ETHUSDT", AGG), ("BTCUSDT", DEPTH), ("BTCUSDT", AGG)),
            "sorted and unique",
        ),
        (("BTCUSDT", "BTCUSDT"), _BTC_PAIRS * 2, "sorted and unique"),
        (("BTCUSDT",), (("BTCUSDT", DEPTH),), "every stream of every symbol"),
        (("BTCUSDT",), (("BTCUSDT", AGG), ("BTCUSDT", DEPTH)), "every stream of every symbol"),
        (("btcusdt",), (("btcusdt", DEPTH), ("btcusdt", AGG)), "not a valid exchange symbol"),
        (["BTCUSDT"], _BTC_PAIRS, "symbols and pairs are tuples"),
        (("BTCUSDT",), list(_BTC_PAIRS), "symbols and pairs are tuples"),
        (("BTCUSDT",), (("BTCUSDT", "depth_100ms"), ("BTCUSDT", "agg_trade")), "every pair is a"),
        (
            ("BTCUSDT",),
            (_NamedPair("BTCUSDT", DEPTH), _NamedPair("BTCUSDT", AGG)),
            "every pair is a",
        ),
        (("BTCUSDT",), (["BTCUSDT", DEPTH], ("BTCUSDT", AGG)), "every pair is a"),
        (("BTCUSDT",), (("BTCUSDT", DEPTH, DEPTH), ("BTCUSDT", AGG)), "every pair is a"),
    ],
)
def test_feed_plan_refuses_inconsistent_direct_construction(
    symbols: Any, pairs: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        FeedPlan(symbols=symbols, pairs=pairs)


def test_feed_plan_refuses_more_symbols_than_one_route_connection_carries() -> None:
    symbols = tuple(sorted(_symbols(MAX_SYMBOLS_CEILING + 1)))
    pairs = tuple((symbol, kind) for symbol in symbols for kind in PaperFeedStream)
    with pytest.raises(ValueError, match="more symbols than one route connection"):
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


def test_ceiling_plan_fills_each_route_connection_with_one_kind() -> None:
    plan = build_feed_plan(_symbols(MAX_SYMBOLS_CEILING), NONE, MAX_SYMBOLS_CEILING)
    assert type(plan) is FeedPlan
    per_route = Counter(ROUTE_OF_STREAM[kind] for _, kind in plan.pairs)
    assert per_route == {StreamRoute.PUBLIC: 900, StreamRoute.MARKET: 900}
    assert max(per_route.values()) <= stream_names.MAX_STREAMS_PER_CONNECTION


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


@pytest.mark.parametrize(
    ("max_symbols", "symbols", "message"),
    [
        (2, ("AUSDT", "BUSDT"), "larger than max_symbols"),
        (1, ("BUSDT", "AUSDT"), "sorted and unique"),
        (1, ("AUSDT", "AUSDT"), "sorted and unique"),
        (1, ("ausdt", "busdt"), "not a valid exchange symbol"),
        (1, ["AUSDT", "BUSDT"], "symbols is a tuple"),
        (True, ("AUSDT", "BUSDT"), "an int is required"),
        (0, ("AUSDT",), r"must be in 1\.\."),
        (
            MAX_SYMBOLS_CEILING + 1,
            tuple(sorted(_symbols(MAX_SYMBOLS_CEILING + 2))),
            r"must be in 1\.\.",
        ),
    ],
)
def test_refusal_refuses_inconsistent_direct_construction(
    max_symbols: Any, symbols: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        FeedPlanRefusal(max_symbols=max_symbols, symbols=symbols)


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


def test_diff_refuses_a_refusal_on_either_side() -> None:
    refusal = build_feed_plan(_symbols(3), NONE, 2)
    assert type(refusal) is FeedPlanRefusal
    with pytest.raises(ValueError, match="two FeedPlan values"):
        plan_diff(EMPTY_PLAN, refusal)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="two FeedPlan values"):
        plan_diff(refusal, EMPTY_PLAN)  # type: ignore[arg-type]


# --- chunking (one kind per frame) ---------------------------------------------------------------


@pytest.mark.parametrize("kind", list(PaperFeedStream))
@pytest.mark.parametrize(
    ("count", "sizes"),
    [(0, []), (1, [1]), (50, [50]), (51, [50, 1]), (100, [50, 50]), (101, [50, 50, 1])],
)
def test_chunks_of_one_kind_hold_at_most_fifty_params(
    kind: PaperFeedStream, count: int, sizes: list[int]
) -> None:
    pairs = _pairs(count, kind)
    frames = chunk_control_params(pairs)
    assert [len(frame) for frame in frames] == sizes
    assert tuple(pair for frame in frames for pair in frame) == pairs


@pytest.mark.parametrize("kind", list(PaperFeedStream))
def test_each_kind_of_a_ceiling_plan_chunks_into_frames_of_that_kind_only(
    kind: PaperFeedStream,
) -> None:
    plan = build_feed_plan(_symbols(MAX_SYMBOLS_CEILING), NONE, MAX_SYMBOLS_CEILING)
    assert type(plan) is FeedPlan
    pairs = tuple(pair for pair in plan.pairs if pair[1] is kind)
    frames = chunk_control_params(pairs)
    assert len(pairs) == 900
    assert [len(frame) for frame in frames] == [50] * 18
    assert all(pair[1] is kind for frame in frames for pair in frame)
    assert tuple(pair for frame in frames for pair in frame) == pairs


def test_chunking_refuses_the_mixed_pairs_of_a_whole_plan() -> None:
    plan = _plan({"BTCUSDT", "ETHUSDT"}, set())
    with pytest.raises(ValueError, match="one stream kind"):
        chunk_control_params(plan.pairs)


@pytest.mark.parametrize(
    ("pairs", "message"),
    [
        ([("BTCUSDT", DEPTH)], "a tuple of pairs is required"),
        ((("BTCUSDT", "depth_100ms"),), "every pair is a"),
        ((("BTCUSDT",),), "every pair is a"),
        ((("btc", DEPTH),), "not a valid exchange symbol"),
        ((["BTCUSDT", DEPTH],), "every pair is a"),
        ((("BTCUSDT", DEPTH), ("BTCUSDT", AGG)), "one stream kind"),
    ],
)
def test_chunking_refuses_what_is_not_a_tuple_of_pairs_of_one_kind(
    pairs: object, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        chunk_control_params(pairs)  # type: ignore[arg-type]


# --- control frames and applying a diff on one route connection ----------------------------------


def test_control_frame_names_its_kind_and_route() -> None:
    depth = FeedControlFrame(method=SUB, pairs=(("BTCUSDT", DEPTH),))
    agg = FeedControlFrame(method=UNSUB, pairs=(("BTCUSDT", AGG),))
    assert (depth.stream, depth.route) == (DEPTH, StreamRoute.PUBLIC)
    assert (agg.stream, agg.route) == (AGG, StreamRoute.MARKET)


@pytest.mark.parametrize(
    ("method", "pairs", "message"),
    [
        ("SUBSCRIBE", (("BTCUSDT", DEPTH),), "SUBSCRIBE or UNSUBSCRIBE"),
        (ControlMethod.PING, (("BTCUSDT", DEPTH),), "SUBSCRIBE or UNSUBSCRIBE"),
        (SUB, (), r"carries 1\.\.50 pairs"),
        (SUB, _pairs(MAX_PARAMS_PER_FRAME + 1), r"carries 1\.\.50 pairs"),
        (SUB, (("BTCUSDT", DEPTH), ("BTCUSDT", AGG)), "one stream kind"),
        (SUB, [("BTCUSDT", DEPTH)], "a tuple of pairs is required"),
    ],
)
def test_control_frame_refuses_inconsistent_direct_construction(
    method: Any, pairs: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        FeedControlFrame(method=method, pairs=pairs)


@pytest.mark.parametrize("kind", list(PaperFeedStream))
def test_opening_the_first_symbol_subscribes_on_the_route_of_each_kind(
    kind: PaperFeedStream,
) -> None:
    frames = connection_frames(EMPTY_PLAN, _plan({"BTCUSDT"}, set()), kind, 0)
    assert frames == (FeedControlFrame(method=SUB, pairs=(("BTCUSDT", kind),)),)
    assert frames[0].route is ROUTE_OF_STREAM[kind]


@pytest.mark.parametrize("kind", list(PaperFeedStream))
def test_closing_the_last_symbol_unsubscribes_on_the_route_of_each_kind(
    kind: PaperFeedStream,
) -> None:
    frames = connection_frames(_plan(set(), {"BTCUSDT"}), EMPTY_PLAN, kind, 1)
    assert frames == (FeedControlFrame(method=UNSUB, pairs=(("BTCUSDT", kind),)),)
    assert _walk(1, frames) == [0]


def test_an_unchanged_plan_gives_no_frame() -> None:
    before = _plan({"BTCUSDT"}, {"BTCUSDT"})
    after = _plan(set(), {"BTCUSDT"})
    assert connection_frames(before, after, DEPTH, 1) == ()


def test_the_frames_of_the_two_routes_split_one_diff_by_kind() -> None:
    before = _plan({"AUSDT", "BUSDT"}, set())
    after = _plan({"BUSDT", "CUSDT"}, set())
    diff = plan_diff(before, after)
    for kind in PaperFeedStream:
        frames = connection_frames(before, after, kind, 2)
        assert [frame.method for frame in frames] == [UNSUB, SUB]
        assert all(frame.stream is kind for frame in frames)
        assert frames[0].pairs == tuple(pair for pair in diff.unsubscribe if pair[1] is kind)
        assert frames[1].pairs == tuple(pair for pair in diff.subscribe if pair[1] is kind)


def test_a_swap_on_a_full_connection_unsubscribes_first_and_never_crosses_the_cap() -> None:
    old = _plan(_named("A", 60), set(), MAX_SYMBOLS_CEILING)
    new = _plan(_named("B", 60), set(), MAX_SYMBOLS_CEILING)
    frames = connection_frames(old, new, DEPTH, PER_CONNECTION_STREAM_CAP)
    assert [(frame.method, len(frame.pairs)) for frame in frames] == [
        (UNSUB, 50),
        (UNSUB, 10),
        (SUB, 50),
        (SUB, 10),
    ]
    counts = _walk(PER_CONNECTION_STREAM_CAP, frames)
    assert counts == [850, 840, 890, 900]
    assert max(counts) <= stream_names.MAX_STREAMS_PER_CONNECTION
    unsubscribed = tuple(pair for frame in frames[:2] for pair in frame.pairs)
    subscribed = tuple(pair for frame in frames[2:] for pair in frame.pairs)
    assert unsubscribed == tuple(pair for pair in old.pairs if pair[1] is DEPTH)
    assert subscribed == tuple(pair for pair in new.pairs if pair[1] is DEPTH)


def test_the_streams_already_held_count_against_the_cap() -> None:
    new = _plan(_named("B", 10), set())
    fits = connection_frames(EMPTY_PLAN, new, AGG, PER_CONNECTION_STREAM_CAP - 10)
    assert _walk(PER_CONNECTION_STREAM_CAP - 10, fits) == [PER_CONNECTION_STREAM_CAP]
    with pytest.raises(ValueError, match="more than 900"):
        connection_frames(EMPTY_PLAN, new, AGG, PER_CONNECTION_STREAM_CAP - 9)


@pytest.mark.parametrize(
    ("previous_symbols", "stream", "held", "message"),
    [
        (NONE, "depth_100ms", 0, "PaperFeedStream member"),
        (NONE, DEPTH, True, "an int is required"),
        (frozenset({"BTCUSDT"}), DEPTH, 0, r"held_streams: must be in 1\.\.900"),
        (
            frozenset({"BTCUSDT"}),
            DEPTH,
            PER_CONNECTION_STREAM_CAP + 1,
            r"held_streams: must be in 1\.\.900",
        ),
    ],
)
def test_connection_frames_refuses_an_inconsistent_budget(
    previous_symbols: frozenset[str], stream: Any, held: Any, message: str
) -> None:
    previous = _plan(previous_symbols, set())
    new = _plan({"ETHUSDT"}, set())
    with pytest.raises(ValueError, match=message):
        connection_frames(previous, new, stream, held)
