"""W5-P03 point-in-time trading range with the W5P1-11 parent link and W5P1-09 versioning
(P10 OP7-C knowledge part 5, slice r4c).

The hand goldens hold A at exactly 2: every bar has a wick of 1 on each side of its close and no
close moves by more than 1, so every true range is 2 and R_set = 3. They pin the zig-zag pivots
and their prices, an equal extreme close that holds the extreme and moves its bar (both swing
directions), the establishment with every recorded field and its id (rebuilt here from the
standard library), the parent link as stored DATA, acceptance on both sides against two closes
and a return, the band edge 0.25 A exactly, the expiry at 300 bars, the extension by a pivot
inside the band and none by a pivot outside it, and the re-initialisations. ``assess_range`` is
pinned at every establishment edge (1.5 A and 6 A, 19 and 20 bars, the touch counts at tol x H,
the efficiency ratio 0.35). The product equals the independent Fraction reference
(``oracles.range_reference``) on generated series, and the W5P1-09 leakage canary appends and
perturbs future bars.

The docstrings that name mutants describe hand-traced controls, not measured kills. Tests
without a named mutant check their stated contracts without a mutation claim. Round 5 (r4c
review MINORs 2 and 3): the mutant "an equal close that does not hold" moved from the ESTABLISH
test (which has no equal close) to its own golden.

Every test here is UNRUN-PENDING-LINUX until the coordinator's Linux legs run it.
"""

import base64
import hashlib
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.scanner.oracles.range_reference import (
    RefBar,
    RefCandidate,
    RefEnd,
    RefExcursion,
    RefPivot,
    RefRange,
    reference_ranges,
)
from trader_domain import risk_stats, scan_features
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.trading_range import (
    ACCEPT_CLOSES,
    ATR_PERIOD,
    ATR_WINDOW_BARS,
    BAND_ATR,
    EFFICIENCY_MAX,
    EXPIRY_BARS,
    FORMULA_TAG,
    HEIGHT_MAX_ATR,
    HEIGHT_MIN_ATR,
    K_SET,
    PIVOTS_K,
    RANGE_PREFIX,
    SPAN_MIN_BARS,
    TOUCH_TOL,
    TOUCHES_MIN,
    Excursion,
    ExcursionOutcome,
    RangeAssessment,
    RangeEnd,
    RangeEndReason,
    RangeEngine,
    RangePivot,
    RangePivotType,
    RangeReplay,
    RangeSide,
    RangeStep,
    TradingRange,
    assess_range,
    trading_ranges,
)

SYMBOL: Final = "ALTUSDT"
H1: Final = Timeframe.H1
HOUR: Final = H1.milliseconds
DAY0: Final = 20_400 * 86_400_000
"""A UTC day boundary (2025-11-08), so an hour boundary; any would do."""
TWO: Final = Fraction(2)
HIGH: Final = RangePivotType.HIGH
LOW: Final = RangePivotType.LOW
ABOVE: Final = RangeSide.ABOVE
BELOW: Final = RangeSide.BELOW
RUNNING: Final = ExcursionOutcome.RUNNING
RETURNED: Final = ExcursionOutcome.RETURNED
ACCEPTED: Final = ExcursionOutcome.ACCEPTED
PARENT: Final = "rng_0123456789ABCDEFGHJKMNPQRS"
"""A well-formed range id of the next higher setup timeframe (26 Crockford characters)."""

_RFC4648: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_TO_CROCKFORD: Final = str.maketrans(_RFC4648, _CROCKFORD)


def at(index: int) -> int:
    """The open time of hourly bar ``index``."""
    return DAY0 + index * HOUR


def closing(index: int) -> int:
    """The close time of hourly bar ``index``."""
    return at(index) + HOUR - 1


def bar(index: int, close: str, *, upper: str = "1", lower: str = "1") -> Candle:
    """A closed 1h TRADE bar opening at ``at(index)``: open = close, high = close + ``upper``,
    low = close - ``lower``."""
    price = Decimal(close)
    return Candle(
        symbol=SYMBOL,
        timeframe=H1,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=at(index),
        close_time_ms=closing(index),
        open=price,
        high=price + Decimal(upper),
        low=price - Decimal(lower),
        close=price,
        volume=Decimal(1),
        quote_volume=price,
        trades=1,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=True,
    )


def series(closes: Sequence[str]) -> list[Candle]:
    """Bars 0, 1, 2, ... with these closes and a wick of 1 on each side."""
    return [bar(index, close) for index, close in enumerate(closes)]


def walk(start: int, *stops: int) -> list[str]:
    """Closes moving by 1 from ``start`` through each stop in turn (``start`` itself excluded)."""
    closes: list[str] = []
    level = start
    for stop in stops:
        step = 1 if stop > level else -1
        while level != stop:
            level += step
            closes.append(str(level))
    return closes


def steps(bars: Sequence[Candle], parent: str | None = None) -> list[RangeStep]:
    engine = RangeEngine(symbol=SYMBOL, timeframe=H1)
    return [engine.step(candle, parent_range_id=parent) for candle in bars]


def replay(bars: Sequence[Candle], parents: Mapping[int, str] | None = None) -> RangeReplay:
    return trading_ranges(bars, symbol=SYMBOL, timeframe=H1, parents=parents)


def oracle_range_id(pivots: Sequence[RangePivot], established_open_ms: int) -> str:
    """GLOSSARY 2.13 ``range_id`` rebuilt from the standard library: the canonical bytes are
    spelled out (sorted keys, no blanks, a price as its plain decimal text) and hashed."""
    rows = ",".join(
        f'{{"confirm_open_ms":{p.confirm_open_ms},"pivot_open_ms":{p.pivot_open_ms},'
        f'"price":"{format(p.price.normalize(), "f")}","type":"{p.pivot_type.value}"}}'
        for p in pivots
    )
    canonical = (
        f'{{"established_open_ms":{established_open_ms},"formula":"trading_range.w5p03.1",'
        f'"pivots":[{rows}],"symbol":"{SYMBOL}","timeframe":"1h"}}'
    ).encode("ascii")
    digest = hashlib.sha256(canonical).digest()
    text = base64.b32encode(digest).decode("ascii").rstrip("=")
    return "rng_" + text.translate(_TO_CROCKFORD)[:26]


# --- the frozen defaults ------------------------------------------------------------------------


def test_frozen_defaults_are_the_card_values_and_a_is_the_w5p04_reading() -> None:
    """Mutant: any changed default (K 4, h_max 5, L_min 19, ...) or another A window."""
    assert FORMULA_TAG == "trading_range.w5p03.1"
    assert RANGE_PREFIX == "rng_"
    assert PIVOTS_K == 5
    assert HEIGHT_MAX_ATR.as_integer_ratio() == (6, 1)
    assert SPAN_MIN_BARS == 20
    assert Fraction(1, 4) == TOUCH_TOL
    assert EFFICIENCY_MAX.as_integer_ratio() == (7, 20)
    assert ACCEPT_CLOSES == 3
    assert EXPIRY_BARS == 300
    assert TOUCHES_MIN == 2
    assert Fraction(3, 2) == K_SET
    assert HEIGHT_MIN_ATR.as_integer_ratio() == (3, 2)
    assert Fraction(1, 4) == BAND_ATR
    assert ATR_PERIOD == risk_stats.ATR_PERIOD == scan_features.ATR_REFERENCE_PERIOD == 14
    assert ATR_WINDOW_BARS == scan_features.ATR_WINDOW_BARS == 150


# --- the hand series: A = 2, R_set = 3 ----------------------------------------------------------

ESTABLISH: Final = ("100",) * 15 + tuple(walk(100, 106, 100, 106, 100, 106, 103))
"""Bars 0-14 flat (14 is the zig-zag origin, the first bar with A), then swings between the
closes 100 and 106: HIGH pivots at bars 20, 32 and 44 (price 107) confirmed at 23, 35 and 47, LOW
pivots at bars 26 and 38 (price 99) confirmed at 29 and 41. The range is established at bar 47:
S 99, Rz 107, H 8 = 4 A, span 47 - 20 = 27 bars, efficiency |103 - 106| / 27 = 1/9."""
PIVOTS: Final = (
    (HIGH, "107", "106", 20, 23),
    (LOW, "99", "100", 26, 29),
    (HIGH, "107", "106", 32, 35),
    (LOW, "99", "100", 38, 41),
    (HIGH, "107", "106", 44, 47),
)


def pivot(kind: RangePivotType, price: str, close: str, index: int, confirm: int) -> RangePivot:
    return RangePivot(
        pivot_type=kind,
        price=Decimal(price),
        close=Decimal(close),
        pivot_open_ms=at(index),
        confirm_open_ms=at(confirm),
        known_ms=closing(confirm),
        atr=TWO,
    )


def established(rows: Sequence[RangeStep]) -> TradingRange:
    made = rows[47].established
    assert made is not None
    return made


def test_a_is_formed_after_fourteen_bars_and_the_zigzag_confirms_the_hand_pivots() -> None:
    """Mutants: A from 13 bars, R = 1 x A or 2 x A (other confirm bars), the pivot price over
    (e, t] in place of (e0, t] (P1 would be 106). ESTABLISH has no equal close after its origin
    (every close moves by 1), so the equal-close mutant is pinned by the next golden."""
    rows = steps(series(ESTABLISH))
    assert [row.atr for row in rows[:14]] == [None] * 14
    assert {row.atr for row in rows[14:]} == {TWO}
    assert [index for index, row in enumerate(rows) if row.pivot is not None] == [
        23,
        29,
        35,
        41,
        47,
    ]
    assert [row.pivot for row in rows if row.pivot is not None] == [pivot(*p) for p in PIVOTS]
    assert all(row.consumed and not row.reset for row in rows)


EQUAL_CLOSE: Final = (
    ("100",) * 15 + tuple(walk(100, 106)) + ("106",) + tuple(walk(106, 100)) + ("100",)
) + tuple(walk(100, 103))
"""Bars 0-14 flat (14 is the origin), the closes 101-106 at bars 15-20, 106 again at bar 21,
105-100 at bars 22-27, 100 again at bar 28, then 101-103 at bars 29-31. The up swing starts at
bar 17 (103 - 100 = R); the equal close of bar 21 holds the extreme 106 and moves e to bar 21,
and bar 24 (106 - 103 = R) confirms the HIGH there, priced 107 over bars 15-24. The down swing
starts at bar 24; the equal close of bar 28 moves e to bar 28, and bar 31 (103 - 100 = R)
confirms the LOW there, priced 99 over bars 22-31."""


def test_an_equal_extreme_close_holds_the_extreme_and_moves_its_bar() -> None:
    """r4c review MINOR 2 (round 5). The tie rule of ``RangeEngine._zigzag``: ``c_t >= E`` in an
    up swing (``c_t <= E`` in a down swing) sets e = t. Mutant: an equal close that does not hold
    (``>`` for ``>=``, or ``<`` for ``<=``, in that test): the equal close is read as a pull-back
    of 0, e stays on the first 106 (bar 20) or the first 100 (bar 27), and the HIGH or the LOW is
    pinned at that bar instead (same price, close and confirm bar)."""
    rows = steps(series(EQUAL_CLOSE))
    assert len(rows) == 32
    assert {row.atr for row in rows[14:]} == {TWO}
    assert [index for index, row in enumerate(rows) if row.pivot is not None] == [24, 31]
    assert [row.pivot for row in rows if row.pivot is not None] == [
        pivot(HIGH, "107", "106", 21, 24),
        pivot(LOW, "99", "100", 28, 31),
    ]
    assert all(row.consumed and not row.reset and row.candidate is None for row in rows)


def test_the_range_is_established_at_the_fifth_pivot_with_every_field() -> None:
    """Mutants: a candidate from four pivots, the span from the first confirm bar (24 bars), the
    efficiency over the confirm bars, the touch counts without the extreme pivot, a parent taken
    from another bar, an id over other inputs."""
    rows = steps(series(ESTABLISH), parent=PARENT)
    assert [index for index, row in enumerate(rows) if row.candidate is not None] == [47]
    assert [index for index, row in enumerate(rows) if row.established is not None] == [47]
    made = established(rows)
    assert made.pivots == tuple(pivot(*p) for p in PIVOTS)
    assert (made.symbol, made.timeframe, made.parent_range_id) == (SYMBOL, H1, PARENT)
    assert (made.established_open_ms, made.known_ms) == (at(47), closing(47))
    assert made.assessment == RangeAssessment(
        support=Decimal(99),
        resistance=Decimal(107),
        height=Decimal(8),
        atr=TWO,
        span_bars=27,
        lows_near=2,
        highs_near=3,
        efficiency=Fraction(1, 9),
        height_atr=Fraction(4),
        height_pct=Fraction(800, 99),
        height_ok=True,
        span_ok=True,
        touches_ok=True,
        efficiency_ok=True,
    )
    assert (made.support, made.resistance, made.height) == (Decimal(99), Decimal(107), Decimal(8))
    assert made.range_id == oracle_range_id(made.pivots, at(47))
    assert (rows[47].active, rows[47].excursions, rows[47].ended) == (made, (), None)


def test_the_parent_range_id_is_stored_data_and_not_an_input_of_the_id() -> None:
    """W5P1-11 / W5P1-09. Mutants: the parent hashed into the id, the parent read at another
    bar than the establishing one."""
    bars = series(ESTABLISH)
    plain = replay(bars).ranges
    linked = replay(bars, parents={at(47): PARENT}).ranges
    elsewhere = replay(bars, parents={at(46): PARENT}).ranges
    assert [made.parent_range_id for made in (*plain, *linked, *elsewhere)] == [None, PARENT, None]
    assert len({made.range_id for made in (*plain, *linked, *elsewhere)}) == 1


@pytest.mark.parametrize(
    "parent",
    [
        "rng_" + "0" * 25,
        "rng_" + "0" * 27,
        "wvr_" + "0" * 26,
        "rng_" + "I" * 26,
        "rng_" + "a" * 26,
        "",
    ],
)
def test_a_malformed_parent_range_id_is_refused(parent: str) -> None:
    """Mutant: no parent validation (the step would consume the bar)."""
    engine = RangeEngine(symbol=SYMBOL, timeframe=H1)
    first = bar(0, "100")
    with pytest.raises(ValueError, match="parent_range_id"):
        engine.step(first, parent_range_id=parent)


def test_the_engine_and_the_replay_validate_their_inputs() -> None:
    """A healthy control first, then each refusal."""
    nothing: Any = "1h"
    engine = RangeEngine(symbol=SYMBOL, timeframe=H1)
    assert engine.step(bar(0, "100"), parent_range_id=PARENT).consumed is True
    with pytest.raises(ValueError, match="symbol"):
        RangeEngine(symbol="", timeframe=H1)
    with pytest.raises(TypeError, match="timeframe"):
        RangeEngine(symbol=SYMBOL, timeframe=nothing)
    with pytest.raises(TypeError, match="Candle"):
        engine.step(nothing)
    with pytest.raises(TypeError, match="Candle"):
        replay([bar(0, "100"), nothing])


def test_a_pivot_record_refuses_what_the_zigzag_cannot_confirm() -> None:
    good = pivot(HIGH, "107", "106", 20, 23)
    other: Any = "HIGH"
    assert replace(good, close=Decimal(107)).close == Decimal(107)
    with pytest.raises(ValueError, match="HIGH price"):
        replace(good, close=Decimal(108))
    with pytest.raises(ValueError, match="confirmed after"):
        replace(good, confirm_open_ms=at(20))
    with pytest.raises(ValueError, match="atr"):
        replace(good, atr=Fraction(0))
    with pytest.raises(ValueError, match="price"):
        replace(good, price=Decimal(0))
    with pytest.raises(TypeError, match="pivot_type"):
        replace(good, pivot_type=other)


# --- the band, the excursions and acceptance ----------------------------------------------------

EXCURSIONS: Final = [
    pytest.param(
        [*walk(103, 106, 108), "108", "108"],
        [
            (ABOVE, 52, 52, 1, "108", RUNNING, 52),
            (ABOVE, 52, 53, 2, "108", RUNNING, 53),
            (ABOVE, 52, 54, 3, "108", ACCEPTED, 54),
        ],
        (RangeEndReason.ACCEPTED_ABOVE, 54),
        id="three-closes-above",
    ),
    pytest.param(
        [*walk(103, 98), "98", "98"],
        [
            (BELOW, 52, 52, 1, "98", RUNNING, 52),
            (BELOW, 52, 53, 2, "98", RUNNING, 53),
            (BELOW, 52, 54, 3, "98", ACCEPTED, 54),
        ],
        (RangeEndReason.ACCEPTED_BELOW, 54),
        id="three-closes-below",
    ),
    pytest.param(
        [*walk(103, 106, 108), "108", "107"],
        [
            (ABOVE, 52, 52, 1, "108", RUNNING, 52),
            (ABOVE, 52, 53, 2, "108", RUNNING, 53),
            (ABOVE, 52, 53, 2, "108", RETURNED, 54),
        ],
        None,
        id="two-closes-then-back",
    ),
    pytest.param(
        [*walk(103, 106, 107), "107.5", "107.5", "107.5"],
        [],
        None,
        id="at-the-band-edge-is-inside",
    ),
    pytest.param(
        [*walk(103, 106, 107), "107.5001", "107.5001", "107.5001"],
        [
            (ABOVE, 52, 52, 1, "107.5001", RUNNING, 52),
            (ABOVE, 52, 53, 2, "107.5001", RUNNING, 53),
            (ABOVE, 52, 54, 3, "107.5001", ACCEPTED, 54),
        ],
        (RangeEndReason.ACCEPTED_ABOVE, 54),
        id="just-beyond-the-band-edge",
    ),
]


@pytest.mark.parametrize(("tail", "reports", "end"), EXCURSIONS)
def test_closes_beyond_the_band_are_reported_and_three_in_a_row_are_acceptance(
    tail: list[str],
    reports: list[tuple[RangeSide, int, int, int, str, ExcursionOutcome, int]],
    end: tuple[RangeEndReason, int] | None,
) -> None:
    """The band is [99 - 0.5, 107 + 0.5]. Mutants: ``>=`` for ``>`` at the band (the edge case
    reports), a margin other than 0.25 A, m_acc 2 (acceptance at 53) or 4, no RETURNED report,
    a streak that survives a close back inside, the establishing range left active."""
    rows = steps(series([*ESTABLISH, *tail]))
    made = established(rows)
    expected = [
        Excursion(
            range_id=made.range_id,
            side=side,
            first_open_ms=at(first),
            last_open_ms=at(last),
            closes=count,
            extreme_close=Decimal(extreme),
            outcome=outcome,
            known_ms=closing(known),
        )
        for side, first, last, count, extreme, outcome, known in reports
    ]
    assert [item for row in rows for item in row.excursions] == expected
    ends = [row.ended for row in rows if row.ended is not None]
    if end is None:
        assert ends == []
        assert rows[-1].active == made
    else:
        reason, index = end
        assert ends == [
            RangeEnd(
                range_id=made.range_id,
                reason=reason,
                ended_open_ms=at(index),
                known_ms=closing(index),
            )
        ]
        assert rows[-1].active is None


def test_no_candidate_is_assessed_while_a_range_is_active() -> None:
    """The LOW pivot at bar 50 (price 102, inside) is confirmed while the range is active.
    Mutant: a candidate at every pivot (a second range over the same pivots at bar 50)."""
    rows = steps(series([*ESTABLISH, *walk(103, 106)]))
    assert rows[50].pivot == pivot(LOW, "102", "103", 47, 50)
    assert (rows[50].candidate, rows[50].established) == (None, None)
    assert rows[50].active == established(rows)


# --- the expiry and the extension -----------------------------------------------------------------


def expiries(rows: Sequence[RangeStep]) -> list[tuple[int, RangeEnd]]:
    return [(index, row.ended) for index, row in enumerate(rows) if row.ended is not None]


def test_the_range_expires_300_bars_after_the_establishing_bar() -> None:
    """Flat closes at 103 confirm no pivot. Mutants: ``>`` for ``>=`` (no end at 347), T_max 299
    (an end at 346)."""
    held = steps(series([*ESTABLISH, *("103",) * 299]))
    assert expiries(held) == []
    assert held[-1].active == established(held)
    rows = steps(series([*ESTABLISH, *("103",) * 300]))
    made = established(rows)
    assert expiries(rows) == [
        (
            347,
            RangeEnd(
                range_id=made.range_id,
                reason=RangeEndReason.EXPIRED,
                ended_open_ms=at(347),
                known_ms=closing(347),
            ),
        )
    ]
    assert rows[-1].active is None


def test_a_pivot_inside_the_band_extends_the_range_in_time_only() -> None:
    """The LOW pivot confirmed at bar 50 (price 102) moves the expiry from 347 to 350; S and Rz
    stay. Mutant: pivots never extend (an end at 347)."""
    rows = steps(series([*ESTABLISH, *walk(103, 106), *("106",) * 300]))
    made = established(rows)
    assert [index for index, row in enumerate(rows) if row.pivot is not None][-1] == 50
    assert rows[349].active == made
    assert expiries(rows) == [
        (
            350,
            RangeEnd(
                range_id=made.range_id,
                reason=RangeEndReason.EXPIRED,
                ended_open_ms=at(350),
                known_ms=closing(350),
            ),
        )
    ]


def test_a_pivot_outside_the_band_does_not_extend_the_range() -> None:
    """The HIGH pivot of bar 52 (close 107.5 inside the band, price 108.5 above 107.5) is
    confirmed at bar 55 and does not move the expiry from 350. Mutants: every pivot extends (no
    end by bar 350), "inside" judged by the pivot's close."""
    tail = [*walk(103, 106, 107), "107.5", "106.5", "105.5", "104.5", *("104.5",) * 295]
    rows = steps(series([*ESTABLISH, *tail]))
    made = established(rows)
    assert rows[55].pivot == pivot(HIGH, "108.5", "107.5", 52, 55)
    assert [item for row in rows for item in row.excursions] == []
    assert expiries(rows) == [
        (
            350,
            RangeEnd(
                range_id=made.range_id,
                reason=RangeEndReason.EXPIRED,
                ended_open_ms=at(350),
                known_ms=closing(350),
            ),
        )
    ]


# --- re-initialisation --------------------------------------------------------------------------


def unusable(change: str) -> Candle:
    probe = bar(48, "103")
    if change == "forming":
        return replace(probe, closed=False)
    if change == "symbol":
        return replace(probe, symbol="OTHERUSDT")
    if change == "timeframe":
        return replace(probe, timeframe=Timeframe.M1, close_time_ms=at(48) + 59_999)
    if change == "kind":
        return replace(probe, kind=CandleKind.MARK)
    return bar(48, "1", lower="1")


@pytest.mark.parametrize("change", ["forming", "symbol", "timeframe", "kind", "zero-low"])
def test_an_unusable_bar_drops_the_active_range_and_is_not_consumed(change: str) -> None:
    """Mutants: a mixed or forming bar consumed into the run, the active range kept."""
    rows = steps([*series(ESTABLISH), unusable(change), bar(49, "103")])
    made = established(rows)
    assert (rows[48].consumed, rows[48].reset, rows[48].dropped, rows[48].active) == (
        False,
        True,
        made,
        None,
    )
    assert (rows[49].consumed, rows[49].reset, rows[49].atr, rows[49].dropped) == (
        True,
        False,
        None,
        None,
    )


def test_a_gap_drops_the_range_and_starts_a_new_run_with_its_bar() -> None:
    """Bar 48 is missing: bar 49 starts a new run, A is formed again after fourteen bars."""
    later = [bar(49 + offset, "103") for offset in range(15)]
    rows = steps([*series(ESTABLISH), *later])
    made = established(rows)
    assert (rows[48].consumed, rows[48].reset, rows[48].dropped, rows[48].active) == (
        True,
        True,
        made,
        None,
    )
    assert [row.atr for row in rows[48:62]] == [None] * 14
    assert rows[62].atr == TWO


def test_a_repeated_bar_reinitialises_from_itself() -> None:
    rows = steps([*series(ESTABLISH), bar(47, "103")])
    assert (rows[48].consumed, rows[48].reset, rows[48].dropped) == (True, True, established(rows))
    assert replay([*series(ESTABLISH), bar(47, "103")]).resets == 1


# --- assess_range at every establishment edge (A = 2: 1.5 A = 3, 6 A = 12) --------------------


def turn(kind: RangePivotType, price: str, index: int) -> RangePivot:
    return pivot(kind, price, price, index, index + 3)


def candidate(highs: Sequence[str], lows: Sequence[str]) -> list[RangePivot]:
    """HIGH, LOW, HIGH, LOW, HIGH with these prices."""
    first, second, third = highs
    low_one, low_two = lows
    return [
        turn(HIGH, first, 0),
        turn(LOW, low_one, 6),
        turn(HIGH, second, 12),
        turn(LOW, low_two, 18),
        turn(HIGH, third, 24),
    ]


def climb(start: str, *moves: str) -> tuple[str, ...]:
    """``start`` and the close after each move."""
    level = Decimal(start)
    closes = [start]
    for move in moves:
        level += Decimal(move)
        closes.append(str(level))
    return tuple(closes)


QUIET: Final = ("106", "105") * 10 + ("106",)
"""21 closes: a span of 20 bars, a path of 20 and no net move (efficiency 0)."""
RATIO: Final = climb("100", *("1.5",) * 9, *("-1",) * 6, "-0.5", *("0",) * 4)
"""21 closes: net 13.5 - 6.5 = 7 over a path of 20, efficiency exactly 0.35."""
RATIO_OVER: Final = climb("100", *("1.5",) * 9, *("-1",) * 6, "-0.4999", *("0",) * 4)
"""Net 7.0001 over a path of 19.9999: just above 0.35."""
TOP: Final = ("112", "112", "112")
FLOOR: Final = ("100", "100")

EDGES: Final = [
    pytest.param(TOP, FLOOR, QUIET, (True, True, True, True), id="height-at-6A"),
    pytest.param(
        ("112", "112", "112.0001"), FLOOR, QUIET, (False, True, True, True), id="above-6A"
    ),
    pytest.param(("103",) * 3, FLOOR, QUIET, (True, True, True, True), id="height-at-1.5A"),
    pytest.param(("102.9999",) * 3, FLOOR, QUIET, (False, True, True, True), id="below-1.5A"),
    pytest.param(TOP, ("100", "103"), QUIET, (True, True, True, True), id="low-touch-at-tol"),
    pytest.param(TOP, ("100", "103.0001"), QUIET, (True, True, False, True), id="low-beyond-tol"),
    pytest.param(("112", "109", "109"), FLOOR, QUIET, (True, True, True, True), id="high-at-tol"),
    pytest.param(
        ("112", "108.9999", "108.9999"), FLOOR, QUIET, (True, True, False, True), id="high-beyond"
    ),
    pytest.param(TOP, FLOOR, QUIET[:-1], (True, False, True, True), id="span-19"),
    pytest.param(TOP, FLOOR, RATIO, (True, True, True, True), id="efficiency-at-0.35"),
    pytest.param(TOP, FLOOR, RATIO_OVER, (True, True, True, False), id="efficiency-above"),
    pytest.param(TOP, FLOOR, ("106",) * 21, (True, True, True, False), id="no-movement"),
]


@pytest.mark.parametrize(("highs", "lows", "closes", "flags"), EDGES)
def test_assess_range_at_every_establishment_edge(
    highs: tuple[str, ...],
    lows: tuple[str, ...],
    closes: tuple[str, ...],
    flags: tuple[bool, bool, bool, bool],
) -> None:
    """Mutants: ``<`` for ``<=`` at 1.5 A, 6 A, the touch reach or er_max; L_min 21; a touch
    count that leaves out the extreme pivot; a span counted in closes (21)."""
    pivots = candidate(highs, lows)
    values = [Decimal(close) for close in closes]
    result = assess_range(pivots, values, TWO)
    verdict = (result.height_ok, result.span_ok, result.touches_ok, result.efficiency_ok)
    assert verdict == flags
    assert result.established is all(flags)
    assert result.span_bars == len(closes) - 1


def test_assess_range_reports_the_exact_measures() -> None:
    at_six = assess_range(candidate(TOP, FLOOR), [Decimal(c) for c in QUIET], TWO)
    assert (at_six.support, at_six.resistance, at_six.height) == (
        Decimal(100),
        Decimal(112),
        Decimal(12),
    )
    assert (at_six.lows_near, at_six.highs_near, at_six.efficiency) == (2, 3, Fraction(0))
    assert (at_six.height_atr, at_six.height_pct, at_six.atr) == (Fraction(6), Fraction(12), TWO)
    ratio = assess_range(candidate(TOP, FLOOR), [Decimal(c) for c in RATIO], TWO)
    assert ratio.efficiency == Fraction(7, 20)
    flat = assess_range(candidate(TOP, FLOOR), [Decimal(106)] * 21, TWO)
    assert flat.efficiency is None


def test_assess_range_refuses_malformed_candidates() -> None:
    pivots = candidate(TOP, FLOOR)
    closes = [Decimal(c) for c in QUIET]
    highs_only = [turn(HIGH, "112", 6 * k) for k in range(5)]
    nothing: Any = Decimal(2)
    assert assess_range(pivots, closes, TWO).established is True
    with pytest.raises(ValueError, match="exactly"):
        assess_range(pivots[:4], closes, TWO)
    with pytest.raises(ValueError, match="pivot high and a pivot low"):
        assess_range(highs_only, closes, TWO)
    with pytest.raises(ValueError, match="two closes"):
        assess_range(pivots, closes[:1], TWO)
    with pytest.raises(ValueError, match="close"):
        assess_range(pivots, [*closes, Decimal(0)], TWO)
    with pytest.raises(ValueError, match="above zero"):
        assess_range(pivots, closes, Fraction(0))
    with pytest.raises(TypeError, match="Fraction"):
        assess_range(pivots, closes, nothing)


# --- generated series: the product equals the reference ---------------------------------------

SEEDS: Final = 8
LENGTH: Final = 500
PARENT_IDS: Final = ("rng_" + "0" * 26, "rng_" + "1" * 26)


def _draws(seed: int) -> Iterator[int]:
    """A fixed linear congruential sequence (no random module: the series are DATA, not entropy)."""
    state = seed * 2_654_435_761 + 1
    while True:
        state = (state * 1_103_515_245 + 12_345) % 2**31
        yield state >> 8


def generated(seed: int, length: int, *, oddities: bool) -> list[Candle]:
    """An hourly walk on a 0.25 grid pulled towards a centre that jumps every 90 bars (so ranges
    form and break), wicks of 0 to 0.75 on each side, 0.4% missing hours and, with ``oddities``,
    rare forming, foreign and zero-low bars before a regular one."""
    draws = _draws(seed)
    level = centre = 400
    hour = 0
    bars: list[Candle] = []
    for count in range(length):
        hour += 2 if next(draws) % 250 == 0 else 1
        if count % 90 == 89:
            centre = min(700, max(250, centre + next(draws) % 121 - 60))
        pull = max(-4, min(4, (centre - level) // 4))
        level = min(780, max(220, level + next(draws) % 9 - 4 + pull))
        upper = Decimal(next(draws) % 4) / 4
        lower = Decimal(next(draws) % 4) / 4
        candle = bar(hour, str(Decimal(level) / 4), upper=str(upper), lower=str(lower))
        roll = next(draws) % 300
        if oddities and roll == 0:
            bars.append(replace(candle, closed=False))
        elif oddities and roll == 1:
            bars.append(replace(candle, symbol="OTHERUSDT"))
        elif oddities and roll == 2:
            bars.append(replace(candle, low=Decimal(0)))
        bars.append(candle)
    return bars


def parents_of(bars: Sequence[Candle]) -> dict[int, str]:
    """A parent range id on two hours of every three, alternating between two ids."""
    return {
        candle.open_time_ms: PARENT_IDS[(candle.open_time_ms // HOUR) % 2]
        for candle in bars
        if (candle.open_time_ms // HOUR) % 3
    }


def reference_bars(bars: Sequence[Candle]) -> list[RefBar]:
    return [
        RefBar(
            symbol=c.symbol,
            kind=c.kind.value,
            timeframe=c.timeframe.value,
            open_ms=c.open_time_ms,
            close_ms=c.close_time_ms,
            closed=c.closed,
            high=Fraction(c.high),
            low=Fraction(c.low),
            close=Fraction(c.close),
        )
        for c in bars
    ]


def ref_pivot(item: RangePivot) -> RefPivot:
    return RefPivot(
        kind=item.pivot_type.value,
        price=Fraction(item.price),
        close=Fraction(item.close),
        pivot_open_ms=item.pivot_open_ms,
        confirm_open_ms=item.confirm_open_ms,
        known_ms=item.known_ms,
        atr=item.atr,
    )


def ref_candidate(open_ms: int, item: RangeAssessment) -> RefCandidate:
    return RefCandidate(
        open_ms=open_ms,
        support=Fraction(item.support),
        resistance=Fraction(item.resistance),
        height=Fraction(item.height),
        atr=item.atr,
        span_bars=item.span_bars,
        lows_near=item.lows_near,
        highs_near=item.highs_near,
        efficiency=item.efficiency,
        height_atr=item.height_atr,
        height_pct=item.height_pct,
        established=item.established,
    )


def ref_range(item: TradingRange) -> RefRange:
    return RefRange(
        established_open_ms=item.established_open_ms,
        known_ms=item.known_ms,
        parent=item.parent_range_id,
        pivots=tuple(ref_pivot(row) for row in item.pivots),
        candidate=ref_candidate(item.established_open_ms, item.assessment),
    )


def ref_excursion(item: Excursion, keys: Mapping[str, int]) -> RefExcursion:
    return RefExcursion(
        key=keys[item.range_id],
        side=item.side.value,
        first_open_ms=item.first_open_ms,
        last_open_ms=item.last_open_ms,
        closes=item.closes,
        extreme_close=Fraction(item.extreme_close),
        outcome=item.outcome.value,
        known_ms=item.known_ms,
    )


def ref_end(item: RangeEnd, keys: Mapping[str, int]) -> RefEnd:
    return RefEnd(
        key=keys[item.range_id],
        reason=item.reason.value,
        ended_open_ms=item.ended_open_ms,
        known_ms=item.known_ms,
    )


def test_product_equals_the_reference_on_generated_series() -> None:
    """Every pivot, candidate (with its verdict), range, excursion, end, dropped range, reset
    and the final active range equal the reference; every id equals its standard-library
    rebuild. Mutants: any rule of the module text changed on one side only."""
    totals: Counter[str] = Counter()
    for seed in range(SEEDS):
        bars = generated(seed, LENGTH, oddities=True)
        parents = parents_of(bars)
        reference = reference_ranges(
            reference_bars(bars), symbol=SYMBOL, timeframe=H1.value, bar_ms=HOUR, parents=parents
        )
        product = replay(bars, parents)
        engine = RangeEngine(symbol=SYMBOL, timeframe=H1)
        assessed: list[RefCandidate] = []
        for candle in bars:
            step = engine.step(candle, parent_range_id=parents.get(candle.open_time_ms))
            if step.candidate is not None:
                assessed.append(ref_candidate(candle.open_time_ms, step.candidate))
        keys = {made.range_id: made.established_open_ms for made in product.ranges}
        assert len(keys) == len(product.ranges), seed
        assert [ref_pivot(item) for item in product.pivots] == list(reference.pivots), seed
        assert assessed == list(reference.candidates), seed
        assert [ref_range(item) for item in product.ranges] == list(reference.ranges), seed
        assert [ref_excursion(item, keys) for item in product.excursions] == list(
            reference.excursions
        ), seed
        assert [ref_end(item, keys) for item in product.ends] == list(reference.ends), seed
        assert [made.established_open_ms for made in product.dropped] == list(reference.dropped), (
            seed
        )
        last = None if product.active is None else product.active.established_open_ms
        assert (last, product.resets) == (reference.active, reference.resets), seed
        for made in product.ranges:
            assert made.range_id == oracle_range_id(made.pivots, made.established_open_ms), seed
        totals["ranges"] += len(product.ranges)
        totals["refused"] += sum(1 for item in assessed if not item.established)
        totals["excursions"] += len(product.excursions)
        totals["ends"] += len(product.ends)
        totals["resets"] += product.resets
    assert all(totals[name] > 0 for name in ("ranges", "refused", "excursions", "ends", "resets"))


# --- W5P1-09: the leakage canary ----------------------------------------------------------------


def _perturbed(bars: Sequence[Candle]) -> list[Candle]:
    """The same hours with other prices."""
    return [
        replace(
            candle,
            open=candle.close + 7,
            high=candle.close + 9,
            low=candle.close + 6,
            close=candle.close + 7,
        )
        for candle in bars
    ]


def known_by(result: RangeReplay, moment: int) -> tuple[tuple[object, ...], ...]:
    """Every object of ``result`` that is known at ``moment``."""
    return (
        tuple(item for item in result.pivots if item.known_ms <= moment),
        tuple(item for item in result.ranges if item.known_ms <= moment),
        tuple(item for item in result.excursions if item.known_ms <= moment),
        tuple(item for item in result.ends if item.known_ms <= moment),
    )


def test_leakage_canary_future_bars_never_change_an_established_range() -> None:
    """W5P1-09: append or perturb the bars after t; no pivot, range, excursion or end known at
    or before t changes. Mutants: A through bar t's successor, a pivot dated at its extreme bar,
    a range re-read at a later pivot."""
    for seed in range(4):
        bars = generated(seed, 400, oddities=False)
        last = (bars[-1].open_time_ms - DAY0) // HOUR
        future = _perturbed([bar(last + offset, "150") for offset in range(1, 41)])
        full = replay(bars)
        extended = replay([*bars, *future])
        for cut in (60, 140, 230, 315, 399):
            moment = bars[cut - 1].close_time_ms
            head = replay(bars[:cut])
            changed = replay([*bars[:cut], *_perturbed(bars[cut:])])
            expected = known_by(head, moment)
            assert known_by(head, moment + 10 * HOUR) == expected, (seed, cut)
            for result in (full, extended, changed):
                assert known_by(result, moment) == expected, (seed, cut)
