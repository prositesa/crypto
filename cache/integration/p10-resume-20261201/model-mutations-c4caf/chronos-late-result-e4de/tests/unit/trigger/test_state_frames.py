"""States and facts at their coordinates, product and oracle side by side (task OP6-R, round 5).

The product keys a state by (scope, kind, tf) and a fact by (scope, name, tf, window_s) and reads
a state of a timeframe for one bar of it plus ``bar_grace_ms``; the oracle now does the same from
the plan's text (``oracles/fraction_eval.py``, readings of round 5: 6.6 at PLAN:1112, LR-2 at
PLAN:2625 and LR-4 at PLAN:2663) and the bridge hands each row's coordinates to the product. Each
case runs both evaluators on one stream (``check``: equal rows and hashes, and the expected
decisions of each plan).

Most cases read a predicate through an INVALIDATION beside ``CROSS_UP 2010`` (trades at 2000,
then 2011): TRUE kills the plan at the first trade (``INVALIDATE``), FALSE lets it fire at the
cross (``FIRE``), UNKNOWN suspends it at both trades (``SUSPEND``, twice).

Each control names the mutants that turn it RED (lesson 81); every one is traced by hand against
both evaluators:

* M1 tf dropped from the state key (oracle ``states`` or the product's ``_StateKey``): the S5
  rows ``down_4h_only``, ``down_none_only``, ``up_1h_then_down_4h`` and
  ``up_1h_then_down_none``; both S3 rows; the S7 rows ``true_1m_only`` and
  ``false_5m_then_true_none``.
* M2 window dropped from the fact key: every V7 row.
* M3 tf dropped from the fact key: both P5 rows.
* M4 a frame state aged at the generic 2 h: the age rows ``s5_1h_past``, ``s7_5m_past`` and
  ``s3_4h_at``, and ``test_an_invalidation_s5_past_its_age_suspends[stale]``.
* M5 a frame state aged one bar without the grace: the age rows ``s5_1h_at``, ``s7_5m_at`` and
  ``s3_4h_at``.
* M6 ``>`` for ``>=`` at the age edge (a row exactly its max age old read as stale): every age
  row ending in ``_at``.
* M7 the bridge publishing every fact at NONE/0 and every state at NONE: the S5 rows
  ``down_1h``, ``up_1h``, ``inside_1h`` and ``up_1h_then_down_4h`` (the product reads nothing
  at 1h and suspends), both S3 rows, the S7 rows ``true_5m`` and ``false_5m``, the V7 rows
  ``80_at_300_20_at_3600`` and ``20_at_300_80_at_3600``, both P5 rows, the age rows
  ``s5_1h_at``, ``s7_5m_at`` and ``s3_4h_at``, and
  ``test_an_invalidation_s5_past_its_age_suspends[republished]``.
* M8 a numeric state (S10) read at the fact age (60 s): the age row ``s10_none_at``.
* M9 S1/S2 read at the state age of their frame (2 h): the age row ``s2_none_past``.
* M10 bars keyed without their timeframe: ``test_v1_reads_the_bars_of_its_own_timeframe[1m]``.
* M11 the age check dropped (a state never ages): every age row ending in ``_past`` and
  ``test_an_invalidation_s5_past_its_age_suspends[stale]``.
* M12 a newer row not replacing the older one at its key:
  ``test_an_invalidation_s5_past_its_age_suspends[republished]``.
* M13 the V1 window counted in 1m bars whatever its tf (5 bars, ratio 9000 / 5000 = 1.8):
  ``test_v1_reads_the_bars_of_its_own_timeframe[5m]``.

Not restated here: the product's bar-series age (a series whose newest closed bar is older than
one bar plus the grace is UNKNOWN, plan_eval.py ``_Pass.bars``). The plan gives a bar series no
max age, so the oracle's ``_eval_bars`` reads the newest closed bars however old; the V1 case
keeps its bars fresh, where both agree.

Owner document: ``.cache/p10-design/PLAN.md`` 6.6 and the LR amendments named above; the r2a and
r3a review MINOR (the oracle read every state at the 2 h age with no tf).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import pytest

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.bridge import BothRuns, kinds_of, paired, run_both
from tests.unit.trigger.support.events import Stream
from tests.unit.trigger.support.plans import SYMBOL, T0, ocross, oplan
from trader_domain import clock

TRUE_KILLS: Final = ["INVALIDATE"]
FALSE_FIRES: Final = ["FIRE"]
UNKNOWN_SUSPENDS: Final = ["SUSPEND", "SUSPEND"]
HOUR_STATE_AGE_MS: Final = 3_610_000
"""A 1h state: one 1h bar plus the 10 s grace (LR-4's "one bar plus bar_grace_ms 10 s")."""
FIVE_MINUTE_STATE_AGE_MS: Final = 310_000
FOUR_HOUR_STATE_AGE_MS: Final = 14_410_000
STATE_AGE_MS: Final = 7_200_000
"""A state without a timeframe: the generic 2 h (LR-4, LR-2's C6)."""
BTC_STATE_AGE_MS: Final = 70_000

S5_DOWN_1H: Final = oracle.Pred("DONCHIAN_BREAK", "IS", "1", "STATE", tf="1h", ref="DOWN")
S3_RANGE_1H: Final = oracle.Pred("REGIME_IS", "IS", "1", "STATE", tf="1h", ref="RANGE")
S3_RANGE: Final = oracle.Pred("REGIME_IS", "IS", "1", "STATE", ref="RANGE")
S3_RANGE_4H: Final = oracle.Pred("REGIME_IS", "IS", "1", "STATE", tf="4h", ref="RANGE")
S7_5M: Final = oracle.Pred("COMPRESSION", "IS", "1", "STATE", tf="5m")
S10: Final = oracle.Pred("BREADTH", "GE", "0.6", "FRACTION")
S2: Final = oracle.Pred("BTC_CALM", "IS", "1", "STATE")
V7_300: Final = oracle.Pred("OI_CHANGE", "GE", "50", "BPS", window_s=300)
V7_3600: Final = oracle.Pred("OI_CHANGE", "GE", "50", "BPS", window_s=3600)
P5_1H: Final = oracle.Pred("RANGE_POSITION", "GE", "0.5", "FRACTION", tf="1h")
P5: Final = oracle.Pred("RANGE_POSITION", "GE", "0.5", "FRACTION")
V1_5M: Final = oracle.Pred("VOLUME_RATIO", "GE", "3", "RATIO", tf="5m", window_s=300)


@pytest.fixture(autouse=True)
def _host_clock_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("a replay read the host clock")

    for name in ("now_utc_ns", "now_utc", "monotonic_ns"):
        monkeypatch.setattr(clock.SystemClock, name, refuse)


@dataclass(frozen=True)
class Held:
    """One published row at its coordinates: a state token, or a numeric fact (``fact``)."""

    name: str
    value: str
    tf: str = ""
    window_s: int = 0
    fact: bool = False
    scope: str = SYMBOL

    def onto(self, s: Stream, e: int = T0) -> Stream:
        if self.fact:
            return s.fact(
                e, self.name, self.value, symbol=self.scope, tf=self.tf, window_s=self.window_s
            )
        return s.state(e, self.name, self.value, symbol=self.scope, tf=self.tf)


def check(
    plans: Sequence[oracle.Plan], events: Sequence[oracle.Event], expected: dict[str, list[str]]
) -> BothRuns:
    """Both evaluators give the same rows, and each named plan the expected decisions."""
    both = run_both(plans, events)
    assert both.product_rows == both.oracle_rows
    assert both.product_hash == both.oracle_hash
    ids = {plan.plan_id: paired(plan)[0].plan_id for plan in plans}
    for name, kinds in expected.items():
        assert kinds_of(both.product_rows, ids[name]) == kinds, name
    return both


def _guarded(name: str, *inv: oracle.Pred, activated: int = T0 + 1) -> oracle.Plan:
    """``CROSS_UP 2010`` with ``inv`` as its INVALIDATION, valid beyond the evaluated age."""
    return oplan(name, (ocross("2010"),), inv=inv, activated=activated, until=activated + 600_000)


def _published(rows: Sequence[Held]) -> Stream:
    """The healthy guards, then ``rows`` at T0, then trades at 2000 (T0 + 1 s) and 2011 (T0 +
    2 s)."""
    s = Stream().guards()
    for row in rows:
        row.onto(s)
    return s.trade(T0 + 1_000, "2000").trade(T0 + 2_000, "2011")


# --- states at their timeframe -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param((Held("DONCHIAN_BREAK", "DOWN", "1h"),), TRUE_KILLS, id="down_1h"),
        pytest.param((Held("DONCHIAN_BREAK", "UP", "1h"),), FALSE_FIRES, id="up_1h"),
        pytest.param((Held("DONCHIAN_BREAK", "INSIDE", "1h"),), FALSE_FIRES, id="inside_1h"),
        pytest.param((Held("DONCHIAN_BREAK", "DOWN", "4h"),), UNKNOWN_SUSPENDS, id="down_4h_only"),
        pytest.param((Held("DONCHIAN_BREAK", "DOWN"),), UNKNOWN_SUSPENDS, id="down_none_only"),
        pytest.param(
            (Held("DONCHIAN_BREAK", "UP", "1h"), Held("DONCHIAN_BREAK", "DOWN", "4h")),
            FALSE_FIRES,
            id="up_1h_then_down_4h",
        ),
        pytest.param(
            (Held("DONCHIAN_BREAK", "UP", "1h"), Held("DONCHIAN_BREAK", "DOWN")),
            FALSE_FIRES,
            id="up_1h_then_down_none",
        ),
    ],
)
def test_s5_is_read_at_its_own_timeframe_only(rows: tuple[Held, ...], expected: list[str]) -> None:
    """S5 DONCHIAN_BREAK 1h IS DOWN (LR-2: one token per closed bar of its tf): DOWN at 1h kills,
    UP and INSIDE at 1h read FALSE; a DOWN published at 4h or without a timeframe is no reading
    of the 1h predicate, alone (UNKNOWN) or beside the 1h token (that token decides)."""
    check([_guarded("s5", S5_DOWN_1H)], _published(rows).events, {"s5": expected})


@pytest.mark.parametrize(
    ("rows", "hourly", "plain"),
    [
        pytest.param(
            (Held("REGIME_IS", "RANGE", "1h"), Held("REGIME_IS", "TREND_UP")),
            TRUE_KILLS,
            FALSE_FIRES,
            id="range_1h",
        ),
        pytest.param(
            (Held("REGIME_IS", "RANGE"), Held("REGIME_IS", "TREND_UP", "1h")),
            FALSE_FIRES,
            TRUE_KILLS,
            id="range_none",
        ),
    ],
)
def test_s3_with_and_without_a_timeframe_read_their_own_tokens(
    rows: tuple[Held, ...], hourly: list[str], plain: list[str]
) -> None:
    """S3 REGIME_IS takes an optional tf: a 1h plan and a plan without tf, on one stream that
    publishes RANGE at one timeframe and TREND_UP at the other, each read their own token."""
    plans = [_guarded("s3_1h", S3_RANGE_1H), _guarded("s3", S3_RANGE)]
    check(plans, _published(rows).events, {"s3_1h": hourly, "s3": plain})


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param((Held("COMPRESSION", "TRUE", "5m"),), TRUE_KILLS, id="true_5m"),
        pytest.param((Held("COMPRESSION", "FALSE", "5m"),), FALSE_FIRES, id="false_5m"),
        pytest.param((Held("COMPRESSION", "TRUE", "1m"),), UNKNOWN_SUSPENDS, id="true_1m_only"),
        pytest.param(
            (Held("COMPRESSION", "FALSE", "5m"), Held("COMPRESSION", "TRUE")),
            FALSE_FIRES,
            id="false_5m_then_true_none",
        ),
    ],
)
def test_s7_is_read_at_its_own_timeframe_only(rows: tuple[Held, ...], expected: list[str]) -> None:
    """S7 COMPRESSION 5m IS 1 (a boolean state with an optional tf): only the 5m token is read."""
    check([_guarded("s7", S7_5M)], _published(rows).events, {"s7": expected})


# --- state ages ----------------------------------------------------------------------------------

_AGED: Final = (
    ("s5_1h", S5_DOWN_1H, Held("DONCHIAN_BREAK", "DOWN", "1h"), HOUR_STATE_AGE_MS),
    ("s7_5m", S7_5M, Held("COMPRESSION", "TRUE", "5m"), FIVE_MINUTE_STATE_AGE_MS),
    ("s3_4h", S3_RANGE_4H, Held("REGIME_IS", "RANGE", "4h"), FOUR_HOUR_STATE_AGE_MS),
    ("s3_none", S3_RANGE, Held("REGIME_IS", "RANGE"), STATE_AGE_MS),
    ("s10_none", S10, Held("BREADTH", "0.7", fact=True, scope="GLOBAL"), STATE_AGE_MS),
    ("s2_none", S2, Held("BTC_CALM", "TRUE", scope="GLOBAL"), BTC_STATE_AGE_MS),
)
"""(id, predicate, the TRUE row published at T0, its max age in ms)."""


@pytest.mark.parametrize(
    ("inv", "row", "age_ms", "expected"),
    [
        pytest.param(inv, row, age + older, kinds, id=f"{name}_{edge}")
        for name, inv, row, age in _AGED
        for older, edge, kinds in ((0, "at", ["INVALIDATE"]), (1, "past", ["SUSPEND"]))
    ],
)
def test_a_state_is_read_up_to_its_max_age_inclusive(
    inv: oracle.Pred, row: Held, age_ms: int, expected: list[str]
) -> None:
    """A TRUE state published at T0 and read by a plan activated at a clock tick ``age_ms``
    later: exactly its max age old it is read (TRUE kills the plan), one ms older it is UNKNOWN
    (SUSPEND). A state of a timeframe lives one bar of it plus 10 s (1h: 3,610,000 ms; 5m:
    310,000; 4h: 14,410,000), a state without one 2 h, S10 (a numeric state) too, and S2 70 s."""
    at = T0 + age_ms
    s = row.onto(Stream().guards()).tick(at)
    check([_guarded("aged", inv, activated=at)], s.events, {"aged": expected})


def _hour_state_then_cross(*, republish: bool) -> Stream:
    """S5 1h UP at T0 (republished at the next 1h close T0 + 1 h when ``republish``), the BTC
    state at T0 + 3,606 s, then trades at 2000 (T0 + 3,609 s) and 2011 (T0 + 3,611 s, 1 s past
    the first token's 3,610 s)."""
    s = Stream().guards().state(T0, "DONCHIAN_BREAK", "UP", tf="1h")
    if republish:
        s.state(T0 + 3_600_000, "DONCHIAN_BREAK", "UP", tf="1h")
    s.btc(T0 + 3_606_000)
    return s.trade(T0 + 3_609_000, "2000").trade(T0 + 3_611_000, "2011")


@pytest.mark.parametrize(
    ("republish", "expected"),
    [pytest.param(False, ["SUSPEND"], id="stale"), pytest.param(True, ["FIRE"], id="republished")],
)
def test_an_invalidation_s5_past_its_age_suspends(republish: bool, expected: list[str]) -> None:
    """An INVALIDATION S5 1h IS DOWN reads its UP token FALSE while it is at most one 1h bar plus
    10 s old; at the crossing trade 3,611 s after it, the token is past its age, so the plan
    SUSPENDs instead of firing (R-5). With the token republished at the next close, it fires."""
    plan = _guarded("s5_lapse", S5_DOWN_1H, activated=T0 + 3_605_000)
    check([plan], _hour_state_then_cross(republish=republish).events, {"s5_lapse": expected})


# --- facts at their window and timeframe ---------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "short", "long"),
    [
        pytest.param(
            (
                Held("OI_CHANGE", "80", window_s=300, fact=True),
                Held("OI_CHANGE", "20", window_s=3600, fact=True),
            ),
            TRUE_KILLS,
            FALSE_FIRES,
            id="80_at_300_20_at_3600",
        ),
        pytest.param(
            (
                Held("OI_CHANGE", "20", window_s=300, fact=True),
                Held("OI_CHANGE", "80", window_s=3600, fact=True),
            ),
            FALSE_FIRES,
            TRUE_KILLS,
            id="20_at_300_80_at_3600",
        ),
        pytest.param(
            (Held("OI_CHANGE", "80", fact=True),),
            UNKNOWN_SUSPENDS,
            UNKNOWN_SUSPENDS,
            id="80_without_window",
        ),
    ],
)
def test_v7_reads_the_fact_of_its_own_window(
    rows: tuple[Held, ...], short: list[str], long: list[str]
) -> None:
    """V7 OI_CHANGE GE 50 bps over 300 s and over 3600 s, published at both windows with
    different values: each plan reads its own window (80 kills, 20 lets it fire); a fact
    published without a window is no reading of either."""
    plans = [_guarded("oi_300", V7_300), _guarded("oi_3600", V7_3600)]
    check(plans, _published(rows).events, {"oi_300": short, "oi_3600": long})


@pytest.mark.parametrize(
    ("rows", "hourly", "plain"),
    [
        pytest.param(
            (
                Held("RANGE_POSITION", "0.8", "1h", fact=True),
                Held("RANGE_POSITION", "0.2", fact=True),
            ),
            TRUE_KILLS,
            FALSE_FIRES,
            id="high_at_1h",
        ),
        pytest.param(
            (
                Held("RANGE_POSITION", "0.2", "1h", fact=True),
                Held("RANGE_POSITION", "0.8", fact=True),
            ),
            FALSE_FIRES,
            TRUE_KILLS,
            id="high_without_tf",
        ),
    ],
)
def test_p5_reads_the_fact_of_its_own_timeframe(
    rows: tuple[Held, ...], hourly: list[str], plain: list[str]
) -> None:
    """P5 RANGE_POSITION GE 0.5 at 1h and without tf, published at both with different values:
    each plan reads its own timeframe's fact."""
    plans = [_guarded("p5_1h", P5_1H), _guarded("p5", P5)]
    check(plans, _published(rows).events, {"p5_1h": hourly, "p5": plain})


# --- bars at their timeframe ---------------------------------------------------------------------


def _bars_then_cross(tf: str) -> Stream:
    """70 closed bars of ``tf`` with quote volume 1000, then one of 5000 opening at T0 (its close
    is T0 + one bar), the BTC state at T0 + 300 s and trades at 2005, 2009 and 2011 just after."""
    bar_ms = oracle.TF_MS[tf]
    s = Stream().guards(e=T0 - 1)
    for i in range(70):
        s.bar(T0 + (i - 70) * bar_ms, "1000", tf=tf)
    s.bar(T0, "5000", tf=tf).btc(T0 + 300_000)
    for e, p in ((300_500, "2005"), (301_000, "2009"), (302_000, "2011")):
        s.trade(T0 + e, p)
    return s


@pytest.mark.parametrize(
    ("tf", "expected"), [pytest.param("5m", ["FIRE"], id="5m"), pytest.param("1m", [], id="1m")]
)
def test_v1_reads_the_bars_of_its_own_timeframe(tf: str, expected: list[str]) -> None:
    """V1 VOLUME_RATIO 5m over 300 s GE 3 beside CROSS_UP 2010: with 5m bars (the newest 5000
    against a median of 1000, and 2 s old at the cross) it fires at the 2011 trade; with 1m bars
    only, the 5m series is empty and the plan never fires."""
    plan = oplan("v1", (ocross("2010"), V1_5M), activated=T0 + 300_000)
    stream = _bars_then_cross(tf)
    both = check([plan], stream.events, {"v1": expected})
    if expected:
        assert both.product_rows[0][0] == stream.seq
