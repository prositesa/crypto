"""Targeted adversarial cases for LocalOrderBook (T4 review). Prints PASS/FAIL/NOTE per case."""

import dataclasses
import sys
import time
import traceback
from decimal import Decimal

from trader_domain import order_book as ob

D = Decimal
SYM = "EDGEUSDT"
MAX_ID = 2**63 - 1
results = []


def case(fn):
    try:
        note = fn()
        results.append(("PASS", fn.__name__, note or ""))
    except AssertionError as exc:
        results.append(("FAIL", fn.__name__, f"assert: {exc}"))
    except Exception as exc:  # noqa: BLE001
        results.append(("FAIL", fn.__name__, f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-600:]}"))
    return fn


def delta(first, last, prev, bids=(), asks=(), symbol=SYM):
    return ob.DepthDelta(
        symbol=symbol,
        first_id=first,
        last_id=last,
        prev_id=prev,
        event_ms=1,
        tx_ms=1,
        bids=tuple((D(p), D(q)) for p, q in bids),
        asks=tuple((D(p), D(q)) for p, q in asks),
    )


def snap(last, bids, asks, limit=None):
    return ob.DepthSnapshot(
        last_update_id=last,
        event_ms=1,
        tx_ms=1,
        bids=tuple((D(p), D(q)) for p, q in bids),
        asks=tuple((D(p), D(q)) for p, q in asks),
        requested_limit=limit,
    )


BIDS = (("100", "5"), ("99", "4"), ("98", "3"), ("97", "2"))
ASKS = (("101", "5"), ("102", "4"), ("103", "3"), ("104", "2"))


def book(min_levels=2, max_buf=1000):
    return ob.LocalOrderBook(SYM, max_buf, min_levels)


def must_raise(exc_type, fn):
    try:
        fn()
    except exc_type:
        return True
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"raised {type(exc).__name__} instead of {exc_type.__name__}: {exc}") from exc
    return False


# ---------------------------------------------------------------------------------------------
# constructors
# ---------------------------------------------------------------------------------------------


@case
def delta_constructor_refusals():
    good = dict(symbol=SYM, first_id=5, last_id=6, prev_id=4, event_ms=1, tx_ms=1, bids=(), asks=())
    ob.DepthDelta(**good)
    bad = {
        "symbol empty": dict(symbol=""),
        "symbol None": dict(symbol=None),
        "symbol int": dict(symbol=5),
        "symbol space": dict(symbol="A B"),
        "symbol nul": dict(symbol="A\x00B"),
        "symbol 65 chars": dict(symbol="A" * 65),
        "symbol newline": dict(symbol="A\nB"),
        "U negative": dict(first_id=-1, prev_id=-2),
        "u too big": dict(last_id=2**63),
        "U bool": dict(first_id=True, last_id=True, prev_id=0),
        "U float": dict(first_id=5.0),
        "U str": dict(first_id="5"),
        "U None": dict(first_id=None),
        "U Decimal": dict(first_id=D(5)),
        "U > u": dict(first_id=7),
        "pu == U": dict(prev_id=5),
        "pu > U": dict(prev_id=6),
        "pu negative": dict(prev_id=-1),
        "event_ms negative": dict(event_ms=-1),
        "event_ms bool": dict(event_ms=True),
        "event_ms float": dict(event_ms=1.5),
        "tx_ms str": dict(tx_ms="1"),
        "bids list": dict(bids=[(D(1), D(1))]),
        "bids None": dict(bids=None),
        "level list": dict(bids=([D(1), D(1)],)),
        "level 3-tuple": dict(bids=((D(1), D(1), D(1)),)),
        "level 1-tuple": dict(bids=((D(1),),)),
        "price zero": dict(bids=((D(0), D(1)),)),
        "price negative": dict(bids=((D(-1), D(1)),)),
        "price NaN": dict(bids=((D("NaN"), D(1)),)),
        "price sNaN": dict(bids=((D("sNaN"), D(1)),)),
        "price Inf": dict(bids=((D("Infinity"), D(1)),)),
        "price float": dict(bids=((1.5, D(1)),)),
        "price int": dict(bids=((1, D(1)),)),
        "price str": dict(bids=(("1", D(1)),)),
        "qty negative": dict(bids=((D(1), D(-1)),)),
        "qty NaN": dict(bids=((D(1), D("NaN")),)),
        "qty Inf": dict(asks=((D(1), D("Infinity")),)),
        "qty float": dict(bids=((D(1), 1.0),)),
        "qty int": dict(bids=((D(1), 1),)),
        "price 1E+31": dict(bids=((D("1E+31"), D(1)),)),
        "price 1E-31": dict(bids=((D("1E-31"), D(1)),)),
        "qty 1E+31": dict(bids=((D(1), D("1E+31")),)),
        "duplicate price": dict(bids=((D(1), D(1)), (D(1), D(2)))),
        "duplicate price repr": dict(asks=((D("1.0"), D(1)), (D("1.00"), D(2)))),
        "duplicate zero qty": dict(asks=((D("1"), D(0)), (D("1"), D(0)))),
        "too many levels": dict(bids=tuple((D(i + 1), D(1)) for i in range(ob.MAX_LEVELS_PER_SIDE + 1))),
    }
    survivors = []
    for name, override in bad.items():
        args = {**good, **override}
        try:
            ob.DepthDelta(**args)
        except ValueError:
            continue
        except Exception as exc:  # noqa: BLE001
            survivors.append(f"{name}: wrong exception {type(exc).__name__}")
            continue
        survivors.append(f"{name}: ACCEPTED")
    assert not survivors, survivors
    # accepted unusual-but-legal forms
    ob.DepthDelta(**{**good, "bids": ((D("1.00"), D("-0")),)})
    ob.DepthDelta(**{**good, "bids": ((D("1E+30"), D("1E-30")),)})
    ob.DepthDelta(**{**good, "first_id": 1, "last_id": 1, "prev_id": 0})
    ob.DepthDelta(**{**good, "first_id": MAX_ID, "last_id": MAX_ID, "prev_id": MAX_ID - 1})
    ob.DepthDelta(**{**good, "bids": tuple((D(i + 1), D(1)) for i in range(ob.MAX_LEVELS_PER_SIDE))})
    return f"{len(bad)} refusals, all ValueError"


@case
def snapshot_constructor_refusals():
    good = dict(last_update_id=5, event_ms=1, tx_ms=1, bids=((D(2), D(1)), (D(1), D(1))), asks=((D(3), D(1)),))
    ob.DepthSnapshot(**good)
    bad = {
        "id negative": dict(last_update_id=-1),
        "id too big": dict(last_update_id=2**63),
        "id bool": dict(last_update_id=False),
        "bids ascending": dict(bids=((D(1), D(1)), (D(2), D(1)))),
        "bids equal": dict(bids=((D(2), D(1)), (D(2), D(1)))),
        "bids equal repr": dict(bids=((D("2.0"), D(1)), (D("2.00"), D(1)))),
        "asks descending": dict(asks=((D(4), D(1)), (D(3), D(1)))),
        "qty zero": dict(bids=((D(2), D(0)),)),
        "qty neg zero": dict(bids=((D(2), D("-0")),)),
        "qty negative": dict(bids=((D(2), D(-1)),)),
        "limit zero": dict(requested_limit=0),
        "limit bool": dict(requested_limit=True),
        "limit float": dict(requested_limit=5.0),
        "limit too big": dict(requested_limit=ob.MAX_LEVELS_PER_SIDE + 1),
        "limit < len": dict(requested_limit=1),
        "too many": dict(bids=tuple((D(10_000 - i), D(1)) for i in range(ob.MAX_LEVELS_PER_SIDE + 1))),
    }
    survivors = []
    for name, override in bad.items():
        try:
            ob.DepthSnapshot(**{**good, **override})
        except ValueError:
            continue
        except Exception as exc:  # noqa: BLE001
            survivors.append(f"{name}: wrong exception {type(exc).__name__}")
            continue
        survivors.append(f"{name}: ACCEPTED")
    assert not survivors, survivors
    ob.DepthSnapshot(**{**good, "bids": (), "asks": ()})  # an expired contract answers empty
    return f"{len(bad)} refusals"


@case
def book_constructor_refusals():
    for args in (
        (None, 10, 1),
        ("", 10, 1),
        (5, 10, 1),
        (SYM, 0, 1),
        (SYM, True, 1),
        (SYM, 1.5, 1),
        (SYM, 2**63, 1),
        (SYM, 10, 0),
        (SYM, 10, True),
        (SYM, 10, ob.MAX_LEVELS_PER_SIDE + 1),
    ):
        assert must_raise(ValueError, lambda a=args: ob.LocalOrderBook(*a)), args
    ob.LocalOrderBook(SYM, 1, 1)
    ob.LocalOrderBook(SYM, MAX_ID, ob.MAX_LEVELS_PER_SIDE)


# ---------------------------------------------------------------------------------------------
# synchronisation scenarios
# ---------------------------------------------------------------------------------------------


@case
def events_before_snapshot_join_variants():
    # (L, event U,u,pu, expected SyncOutcome)
    cases = [
        ("L inside", 100, (90, 110, 80), "SYNCED"),
        ("L == u", 100, (90, 100, 80), "SYNCED"),
        ("L == U", 100, (100, 105, 90), "SYNCED"),
        ("U==u==L", 100, (100, 100, 90), "SYNCED"),
        ("pu == L", 100, (110, 120, 100), "SYNCED"),
        ("L older than buffer", 100, (110, 120, 105), "NEEDS_NEW_SNAPSHOT"),
        ("L in id gap", 100, (110, 120, 95), "NEEDS_NEW_SNAPSHOT"),
        ("L == 0 pu == 0", 0, (1, 5, 0), "SYNCED"),
        ("event wholly before", 100, (50, 60, 40), "SEEDED"),
    ]
    for name, L, (u0, u1, pu), expected in cases:
        b = book()
        assert b.buffer(delta(u0, u1, pu, bids=(("100", "9"),))).value == "BUFFERING", name
        out = b.load_snapshot(snap(L, BIDS, ASKS))
        assert out.value == expected, (name, out)
        if expected == "SYNCED":
            assert b.state.value == "SYNCED" and b.last_update_id == u1, name
            assert b.top().bid_quantity == D(9), name
        if expected == "NEEDS_NEW_SNAPSHOT":
            assert b.state.value == "STALE_SNAPSHOT" and b.buffered_events == 1, name
            assert b.top() is None and b.view() is None
        if expected == "SEEDED":
            assert b.last_update_id == L and b.buffered_events == 0
    return f"{len(cases)} join variants"


@case
def snapshot_first_then_events():
    b = book()
    assert b.load_snapshot(snap(100, BIDS, ASKS)).value == "SEEDED"
    # u < L ignored
    assert b.apply(delta(90, 99, 80)).value == "IGNORED_OLD"
    assert b.state.value == "SEEDED"
    # u == L covers (U<=L<=u)
    assert b.apply(delta(95, 100, 90, bids=(("100", "1"),))).value == "APPLIED"
    assert b.state.value == "SYNCED" and b.top().bid_quantity == D(1)
    # variants of the first event
    for first, expected in (
        ((101, 105, 100), "APPLIED"),  # pu == L
        ((100, 105, 90), "APPLIED"),
        ((101, 105, 99), "GAP"),  # pu < L < U : id gap
        ((110, 120, 105), "GAP"),
    ):
        b = book()
        b.load_snapshot(snap(100, BIDS, ASKS))
        assert b.apply(delta(*first)).value == expected, (first, expected)
    return "ok"


@case
def synced_chain_rules():
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 110, 100, bids=(("100", "7"),))).value == "APPLIED"
    version = b.version
    assert b.apply(delta(101, 110, 100, bids=(("100", "1"),))).value == "IGNORED_OLD"  # duplicate with other content
    assert b.version == version and b.top().bid_quantity == D(7)
    assert b.apply(delta(90, 99, 80)).value == "IGNORED_OLD"  # replay older
    assert b.apply(delta(108, 112, 107)).value == "GAP"  # overlapping, not chained
    assert b.state.value == "DESYNC" and b.top() is None
    # gap of exactly one id: pu = last + 1 is not possible (pu<U): pu=last+1,U=last+2
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    b.apply(delta(101, 110, 100))
    assert b.apply(delta(112, 113, 111)).value == "GAP"
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    b.apply(delta(101, 110, 100))
    assert b.apply(delta(111, 111, 109)).value == "GAP"  # pu one below last
    # u == last (equal end) is old, even if pu == last
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    b.apply(delta(101, 110, 100))
    assert b.apply(delta(105, 110, 100)).value == "IGNORED_OLD"
    return "ok"


@case
def int64_edges():
    b = book()
    b.load_snapshot(snap(MAX_ID - 5, BIDS, ASKS))
    assert b.apply(delta(MAX_ID - 4, MAX_ID - 3, MAX_ID - 5)).value == "APPLIED"
    assert b.apply(delta(MAX_ID - 2, MAX_ID, MAX_ID - 3)).value == "APPLIED"
    assert b.last_update_id == MAX_ID
    assert b.apply(delta(MAX_ID, MAX_ID, MAX_ID - 1)).value == "IGNORED_OLD"
    assert b.apply(delta(MAX_ID - 2, MAX_ID, MAX_ID - 3)).value == "IGNORED_OLD"
    b2 = book()
    assert b2.load_snapshot(snap(MAX_ID, BIDS, ASKS)).value == "SEEDED"
    assert b2.apply(delta(MAX_ID, MAX_ID, MAX_ID - 1)).value == "APPLIED"
    b3 = book()
    assert b3.load_snapshot(snap(0, BIDS, ASKS)).value == "SEEDED"
    assert b3.apply(delta(1, 1, 0)).value == "APPLIED"
    b4 = book()
    b4.buffer(delta(1, 2, 0))
    assert b4.load_snapshot(snap(0, BIDS, ASKS)).value == "SYNCED"  # pu == L == 0
    # ids beyond int64 are refused at construction
    assert must_raise(ValueError, lambda: delta(2**63, 2**63, 2**63 - 1))
    return "ok"


@case
def zero_removal_of_unknown_and_empty_side():
    b = book(min_levels=1)
    b.load_snapshot(snap(100, BIDS, ASKS, limit=50))
    out = b.apply(delta(101, 101, 100, bids=(("50", "0"), ("100.0", "0")), asks=(("500", "0"),)))
    assert out.value == "APPLIED"
    assert b.counters.unknown_level_removals == 2, b.counters.unknown_level_removals
    assert b.top().bid == D(99)
    # empty the ask side
    out = b.apply(delta(102, 102, 101, asks=tuple((p, "0") for p, _ in ASKS)))
    assert out.value == "THIN" and b.state.value == "DESYNC", out
    assert b.counters.thin == 1
    assert b.top() is None and b.view() is None
    # a side with fewer than min_levels
    b = book(min_levels=3)
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 101, 100, bids=(("100", "0"), ("99", "0")))).value == "THIN"


@case
def crossed_and_locked():
    for bids, asks in ((("101", "1"),), ()), ((), (("100", "1"),)), ((("101", "1"),), (("101", "0"),)):
        pass
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 101, 100, bids=(("101", "1"),))).value == "CROSSED"  # locked: bid == ask
    assert b.state.value == "DESYNC"
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 101, 100, bids=(("105", "1"),))).value == "CROSSED"
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 101, 100, asks=(("99.5", "1"),))).value == "CROSSED"
    # crossed snapshot
    b = book()
    assert b.load_snapshot(snap(100, (("101", "1"), ("100", "1")), (("101", "1"), ("102", "1")))).value == "INVALID"
    assert b.state.value == "DESYNC" and b.counters.crossed == 1
    # crossed in replay
    b = book()
    b.buffer(delta(95, 105, 90, bids=(("110", "1"),)))
    assert b.load_snapshot(snap(100, BIDS, ASKS)).value == "INVALID"
    assert b.state.value == "DESYNC" and b.counters.crossed == 1


@case
def trailing_zero_prices():
    b = book()
    b.load_snapshot(snap(100, (("100.50", "5"), ("99", "4")), (("101.0", "5"), ("102", "4")), limit=50))
    # remove 100.5 with other spelling, change 101 with other spelling
    b.apply(delta(101, 101, 100, bids=(("100.5000", "0"), ("98.1", "2")), asks=(("101", "7"), ("1.02E+2", "3"))))
    top = b.top()
    assert top.bid == D(99) and top.ask == D(101) and top.ask_quantity == D(7)
    view = b.view()
    assert [p for p, _ in view.bids] == [D(99), D("98.1")] and [p for p, _ in view.asks] == [D(101), D(102)]
    assert dict(view.asks)[D(102)] == D(3)
    # internal agreement
    assert len(b._asks.prices) == len(b._asks.quantities) == 2  # noqa: SLF001
    return "price objects kept: " + ",".join(str(p) for p, _ in view.asks)


@case
def thin_snapshots_and_frontier():
    # fewer than requested -> known entirely
    b = book(min_levels=2)
    b.load_snapshot(snap(100, BIDS, ASKS, limit=10))
    view = b.view()
    assert view.complete_bid and view.complete_ask and view.bid_frontier is None and view.known_depth_bps_bid is None
    b.apply(delta(101, 101, 100, bids=(("10", "3"),)))  # deep, accepted
    assert D(10) in dict(b.view().bids)
    # exactly at the limit -> cut off
    b = book(min_levels=2)
    b.load_snapshot(snap(100, BIDS, ASKS, limit=4))
    view = b.view()
    assert not view.complete_bid and view.bid_frontier == D(97) and view.ask_frontier == D(104)
    b.apply(delta(101, 101, 100, bids=(("96", "3"), ("97", "0")), asks=(("200", "1"),)))
    assert b.counters.levels_beyond_frontier == 2
    assert [p for p, _ in b.view().bids] == [D(100), D(99), D(98)]
    # unknown limit -> treated as cut
    b = book(min_levels=2)
    b.load_snapshot(snap(100, BIDS, ASKS, limit=None))
    assert b.view().bid_frontier == D(97)
    # empty sides known entirely but THIN
    b = book(min_levels=1)
    assert b.load_snapshot(snap(100, (), (), limit=5)).value == "INVALID"
    # one empty side is THIN
    b = book(min_levels=1)
    assert b.load_snapshot(snap(100, BIDS, (), limit=5)).value == "INVALID"


@case
def buffer_overflow_and_state_refusals():
    b = book(max_buf=3)
    for i in range(3):
        assert b.buffer(delta(10 * i + 1, 10 * i + 5, 10 * i)).value == "BUFFERING"
    assert b.buffer(delta(31, 35, 30)).value == "DESYNC"
    assert b.buffered_events == 0 and b.counters.buffer_overflows == 1
    # misuse in each state does not corrupt
    b = book()
    assert b.apply(delta(1, 2, 0)).value == "NOT_SYNCED"
    assert b.counters.events_not_synced == 1
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.buffer(delta(101, 105, 100)).value == "SEEDED"  # refused
    assert b.load_snapshot(snap(200, BIDS, ASKS)).value == "INVALID" and b.last_update_id == 100
    assert b.counters.refused_calls == 2
    b.mark_resync_limited()
    assert b.state.value == "RESYNC_LIMITED" and b.top() is None
    assert b.buffer(delta(1, 2, 0)).value == "RESYNC_LIMITED"
    assert b.load_snapshot(snap(5, BIDS, ASKS)).value == "INVALID"
    assert b.apply(delta(1, 2, 0)).value == "NOT_SYNCED"
    b.reset()
    assert b.state.value == "EMPTY"


@case
def foreign_symbol_and_garbage_objects():
    b = book()
    assert b.buffer(delta(1, 2, 0, symbol="OTHER")).value == "DESYNC"
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(delta(101, 105, 100, symbol="OTHER")).value == "INVALID"
    assert b.state.value == "DESYNC"
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    assert b.apply(None).value == "INVALID"  # type: ignore[arg-type]
    b = book()
    assert b.buffer("event").value == "DESYNC"  # type: ignore[arg-type]
    b = book()
    assert b.load_snapshot("snap").value == "INVALID"  # type: ignore[arg-type]


@case
def second_line_of_defence_against_malformed_ids():
    """The docstring says a wrong id order built around the constructor is refused by the book."""
    notes = []
    for label, fields in (
        ("U > u", dict(first_id=200, last_id=150, prev_id=100)),
        ("pu >= U", dict(first_id=100, last_id=150, prev_id=100)),
        ("negative ids", dict(first_id=-5, last_id=-3, prev_id=-9)),
    ):
        b = book()
        b.load_snapshot(snap(100, BIDS, ASKS))
        d = delta(101, 105, 100, bids=(("100", "9"),))
        for key, value in fields.items():
            object.__setattr__(d, key, value)
        try:
            out = b.apply(d)
            notes.append(f"{label}: {out.value} state {b.state.value} last {b.last_update_id}")
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{label}: RAISED {type(exc).__name__}: {exc}")
    for label, value in (("str id", "x"), ("float id", 105.5), ("None id", None)):
        b = book()
        b.load_snapshot(snap(100, BIDS, ASKS))
        d = delta(101, 105, 100)
        object.__setattr__(d, "last_id", value)
        try:
            out = b.apply(d)
            notes.append(f"{label}: {out.value} state {b.state.value} last {b.last_update_id!r}")
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{label}: RAISED {type(exc).__name__}")
    return "NOTE " + " | ".join(notes)


@case
def seeded_with_future_snapshot_freezes():
    """A snapshot far ahead of the stream keeps the book SEEDED and ignores every event."""
    b = book()
    assert b.load_snapshot(snap(10**12, BIDS, ASKS)).value == "SEEDED"
    version = b.version
    for i in range(1000):
        out = b.apply(delta(10 * i + 1, 10 * i + 9, 10 * i, bids=(("100", str(i + 1)),)))
        assert out.value == "IGNORED_OLD"
    assert b.state.value == "SEEDED" and b.is_usable and b.version == version
    top = b.top()
    assert top is not None and top.bid_quantity == D(5)
    return f"NOTE state SEEDED, usable, events_ignored_old={b.counters.events_ignored_old}, nothing signals the freeze"


@case
def synced_with_id_space_reset_freezes():
    """If the exchange id counter ever restarts lower, a SYNCED book ignores everything silently."""
    b = book()
    b.load_snapshot(snap(10**12, BIDS, ASKS))
    b.apply(delta(10**12 + 1, 10**12 + 2, 10**12))
    for i in range(100):
        assert b.apply(delta(10 * i + 1, 10 * i + 9, 10 * i)).value == "IGNORED_OLD"
    assert b.state.value == "SYNCED"
    return f"NOTE SYNCED stays SYNCED, ignored={b.counters.events_ignored_old}"


@case
def counters_is_a_copy_and_views_are_immutable():
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    c = b.counters
    c.gaps = 99
    assert b.counters.gaps == 0
    view = b.view()
    assert must_raise(dataclasses.FrozenInstanceError, lambda: setattr(view, "version", 5))
    assert isinstance(view.bids, tuple)
    b.apply(delta(101, 101, 100, bids=(("100", "9"),)))
    assert dict(view.bids)[D(100)] == D(5), "an old view must not change"
    assert dict(b.view().bids)[D(100)] == D(9)
    assert b.view() is b.view()
    assert b.view(2) is not b.view()
    assert must_raise(ValueError, lambda: b.view(0))
    assert must_raise(ValueError, lambda: b.view(True))
    assert must_raise(ValueError, lambda: b.view(-1))
    assert len(b.view(2).bids) == 2 and not b.view(2).complete_bid
    assert len(b.view(500).bids) == 4


@case
def measures_argument_validation():
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS, limit=4))
    v = b.view()
    for bad in (True, 1.5, "5", None, -1, 10_001, D("NaN"), D("Infinity"), D(-1)):
        try:
            ob.depth_within(v, ob.BookSide.BID, bad)
        except (TypeError, ValueError):
            continue
        raise AssertionError(f"depth_within accepted {bad!r}")
    for bad in (D(0), D(-5), D("NaN"), D("Infinity"), 5, 5.0, "5", None):
        try:
            ob.walk_book(v, ob.BookSide.ASK, bad)
        except (TypeError, ValueError):
            continue
        raise AssertionError(f"walk_book accepted {bad!r}")
    # bps = 10000 on bids reaches price 0: everything counts, complete False because frontier
    band = ob.depth_within(v, ob.BookSide.BID, 10_000)
    assert band.quantity == D(14) and band.complete is False
    band = ob.depth_within(v, ob.BookSide.BID, 0)
    assert band.quantity == D(5) and band.complete is True
    # edge exactly at a level is included
    band = ob.depth_within(v, ob.BookSide.BID, D(100))  # 1 percent: 99.0 edge
    assert band.quantity == D(9), band
    band = ob.depth_within(v, ob.BookSide.ASK, D(300))  # edge 104.03 lies beyond the frontier 104
    assert band.quantity == D(14) and band.complete is False, band
    band = ob.depth_within(v, ob.BookSide.ASK, D(200))  # edge 103.02
    assert band.quantity == D(12) and band.complete is True, band
    return "ok"


@case
def view_state_field_and_cache_after_seed_to_synced():
    b = book()
    b.load_snapshot(snap(100, BIDS, ASKS))
    v1 = b.view()
    assert v1.state.value == "SEEDED"
    b.apply(delta(101, 101, 100))  # empty event: content unchanged
    v2 = b.view()
    assert v2.state.value == "SYNCED", v2.state
    assert v2.version > v1.version


@case
def huge_levels_per_side():
    n = ob.MAX_LEVELS_PER_SIDE
    bids = tuple((D(100_000 - i), D(1)) for i in range(n))
    asks = tuple((D(100_001 + i), D(1)) for i in range(n))
    t0 = time.perf_counter()
    b = ob.LocalOrderBook(SYM, 10, 10)
    assert b.load_snapshot(ob.DepthSnapshot(100, 1, 1, bids, asks, n)).value == "SEEDED"
    load_ms = (time.perf_counter() - t0) * 1000
    big = ob.DepthDelta(
        SYM, 101, 101, 100, 1, 1,
        tuple((D(100_000 - i), D(2)) for i in range(n)),
        tuple((D(100_001 + i), D(2)) for i in range(n)),
    )
    t0 = time.perf_counter()
    assert b.apply(big).value == "APPLIED"
    apply_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    v = b.view()
    view_ms = (time.perf_counter() - t0) * 1000
    assert len(v.bids) == n
    t0 = time.perf_counter()
    ob.depth_within(v, ob.BookSide.BID, 10_000)
    ob.walk_book(v, ob.BookSide.ASK, D(10**12))
    measure_ms = (time.perf_counter() - t0) * 1000
    # remove everything level by level
    kill = ob.DepthDelta(SYM, 102, 102, 101, 1, 1, tuple((D(100_000 - i), D(0)) for i in range(n)), ())
    assert b.apply(kill).value == "THIN"
    return f"5000 levels: load {load_ms:.1f} ms, full-side event {apply_ms:.1f} ms, view {view_ms:.1f} ms, measures {measure_ms:.1f} ms"


@case
def snapshot_with_wide_exponent_values_do_not_break_measures():
    b = book()
    bids = ((D("1E+30"), D("1E+30")), (D("5E+29"), D("1E-30")))
    asks = ((D("2E+30"), D("1")), (D("3E+30"), D("1")))
    assert b.load_snapshot(ob.DepthSnapshot(100, 1, 1, bids, asks, 2)).value == "SEEDED"
    v = b.view()
    band = ob.depth_within(v, ob.BookSide.BID, 5000)
    walk = ob.walk_book(v, ob.BookSide.ASK, D("1E+60"))
    return f"band {band.quantity} walk complete={walk.complete}"


@case
def tiny_price_precision():
    b = book()
    bids = ((D("0.00000001"), D("1")), (D("0.00000000"), D("1")))
    try:
        ob.DepthSnapshot(100, 1, 1, bids, (), None)
    except ValueError:
        pass
    bids = ((D("0.00000002"), D("1000000000")), (D("0.00000001"), D("1")))
    asks = ((D("0.00000003"), D("1")), (D("0.00000004"), D("1")))
    assert b.load_snapshot(ob.DepthSnapshot(100, 1, 1, bids, asks, 2)).value == "SEEDED"
    band = ob.depth_within(b.view(), ob.BookSide.BID, 5000)
    assert band.quantity == D(1_000_000_001), band


def main():
    for status, name, note in results:
        first = note.splitlines()[0] if note else ""
        print(f"{status:5} {name:60} {first[:230]}")
        if status == "FAIL" and note:
            print("      " + note.replace("\n", "\n      ")[:1200])
    failed = [r for r in results if r[0] == "FAIL"]
    print(f"{len(results)} cases, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
