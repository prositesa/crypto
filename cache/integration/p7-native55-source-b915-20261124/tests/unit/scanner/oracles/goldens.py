"""The expected decisions of the scanner goldens, computed by the reference oracles only.

``data/*_expected.json`` were written by these functions (``write_expected``; plan law L10:
expected files come from the independent references, never from product output). The tests
compare the product with the files and the files with these functions.

Feeds (the same for the product tests):
  * FX-3 surges: ``calm_bars`` then ``shape_pushes`` of each shape (cost estimate 0.001);
  * FX-4 surges: one closing push per bar (``bar_pushes``), sigma warm-up 60 bars, cost 0.001;
  * FX-4 BtcState: every BTCUSDT bar (warm-up day, then the window), then its close as the mid at
    the bar's close time, evaluated at that time;
  * FX-3 BtcState: 1500 calm BTC bars (+-1 bps at 100000), each followed by its close as a mid at
    its close time, then the BTC_SHOCK trades as mids and each completed minute's bar at the
    minute end, evaluated at every mid;
  * FX-6 regime: one 1h step per closed bar, no context, no 15m bars;
  * FX-4 regime STRESS: the BTCUSDT 1m closes grouped into 15m bars, one 15m step per 15m close
    (and a 1h step at each whole hour), no context.
"""

import hashlib
import json
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Final

from tests.unit.scanner.oracles.btc_reference import BtcReference, BtcRules
from tests.unit.scanner.oracles.regime_reference import (
    HOUR_MS,
    QUARTER_MS,
    Bar,
    Machine,
    RefContext,
    Series,
    evidence,
    groups,
    hour_reference,
    labels,
    moves_reference,
)
from tests.unit.scanner.oracles.scan_reference import (
    RefPush,
    ScanReference,
    SurgeRules,
    surge_decisions,
)
from tests.unit.scanner.support import (
    BTC_SHOCK_SEGMENTS,
    EPOCH,
    MINUTE_MS,
    PUMP_SHAPES,
    bar_pushes,
    calm_bars,
    fx4,
    fx6_hourly,
    shape_pushes,
    shape_trades,
)
from trader_domain.scan_features import KlinePush

DATA: Final = Path(__file__).resolve().parents[1] / "data"
FX4_SIGMA_MIN_BARS: Final = 60
BTC_CALM_BARS: Final = 1500
BTC_BASE: Final = "100000"
SURGE_COST: Final = 0.001

Json = dict[str, object]


def decision_hash(document: object) -> str:
    """The sha256 of the sorted, compact JSON of a decision list (law L7)."""
    text = json.dumps(document, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _surge(warm: list[tuple[int, Decimal, Decimal]], pushes: list[RefPush], sigma_min: int) -> Json:
    ref = ScanReference(
        [(moment, float(close), float(quote)) for moment, close, quote in warm],
        pushes,
        sigma_min_bars=sigma_min,
    )
    sequence = [(push.event_ms, ref.features(k)) for k, push in enumerate(pushes)]
    alarms, records = surge_decisions(sequence, SurgeRules(cost=SURGE_COST))
    return {
        "alarms": [[moment, kind] for moment, kind in alarms],
        "records": [[moment, kind] for moment, kind in records],
    }


def ref_pushes(pushes: Sequence[KlinePush]) -> list[RefPush]:
    """The pushes for the reference."""
    return [
        RefPush(
            push.event_ms,
            push.open_ms,
            float(push.close),
            float(push.quote_volume),
            float(push.taker_buy_quote),
            push.trades,
            push.closed,
        )
        for push in pushes
    ]


def surge_fx3() -> Json:
    """FX-3: per shape, the alarms and records (E relative to EPOCH)."""
    shapes: Json = {}
    for name in PUMP_SHAPES:
        result = _surge(calm_bars(name), ref_pushes(list(shape_pushes(name))), 720)
        shapes[name] = {
            key: [[moment - EPOCH, kind] for moment, kind in value]  # type: ignore[attr-defined]
            for key, value in result.items()
        }
    return shapes


def fx4_rows(day: str, symbol: str) -> list[list[object]]:
    """The FX-4 rows of one symbol-day: the warm-up day (BTCUSDT only), then the window."""
    days: dict[str, dict[str, dict[str, dict[str, list[list[object]]]]]] = fx4()["days"]  # type: ignore[assignment]
    series = days[day]["symbols"][symbol]
    return series.get("klines_warmup", []) + series["klines"]


def fx4_symbols(day: str) -> list[str]:
    """The symbols of one FX-4 day."""
    days: dict[str, dict[str, dict[str, object]]] = fx4()["days"]  # type: ignore[assignment]
    return sorted(days[day]["symbols"])


FX4_DAYS: Final = ("2020-03-12", "2021-05-19", "2025-10-10")


def surge_fx4(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4: per day and symbol, the alarms and records (absolute E)."""
    result: Json = {}
    for day in days:
        result[day] = {
            symbol: _surge(
                [], ref_pushes(list(bar_pushes(symbol, fx4_rows(day, symbol)))), FX4_SIGMA_MIN_BARS
            )
            for symbol in fx4_symbols(day)
        }
    return result


def _changes(readings: list[tuple[int, str]]) -> list[list[object]]:
    out: list[list[object]] = []
    previous = None
    for moment, state in readings:
        if state != previous:
            out.append([moment, state])
            previous = state
    return out


def btc_fx4(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4: per day, the BtcState changes [E, state] at every bar close."""
    result: Json = {}
    for day in days:
        rows = fx4_rows(day, "BTCUSDT")
        bars = [(int(str(r[0])), float(str(r[1]))) for r in rows]
        mids = [(o + MINUTE_MS - 1, close) for o, close in bars]
        ref = BtcReference(bars, mids, BtcRules())
        result[day] = _changes([(moment, ref.reading(moment).state) for moment, _ in mids])
    return result


def btc_fx3_series() -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """The FX-3 BTC_SHOCK feed: (bars [(open_ms, close text)], mids [(E, price text)])."""
    base = Fraction(BTC_BASE)
    bars: list[tuple[int, str]] = []
    for index in range(BTC_CALM_BARS):
        sign = 1 if index % 2 == 0 else -1
        close = base * (1 + Fraction(sign, 10_000))
        bars.append(
            (
                EPOCH - (BTC_CALM_BARS - index) * MINUTE_MS,
                str(Decimal(close.numerator) / close.denominator),
            )
        )
    trades = shape_trades(BTC_SHOCK_SEGMENTS, BTC_BASE, "0.1", "0.001")
    shock = [
        (EPOCH + t.at_ms, str(Decimal(t.price.numerator) / t.price.denominator)) for t in trades
    ]
    mids = [(o + MINUTE_MS - 1, close) for o, close in bars] + shock
    for minute in range(2):
        inside = [
            m for m in mids if EPOCH + minute * MINUTE_MS <= m[0] < EPOCH + (minute + 1) * MINUTE_MS
        ]
        bars.append((EPOCH + minute * MINUTE_MS, inside[-1][1]))
    return bars, mids


def btc_fx3() -> list[list[object]]:
    """FX-3 BTC_SHOCK: the BtcState changes [E - EPOCH, state] at every mid."""
    bars, mids = btc_fx3_series()
    ref = BtcReference(
        [(o, float(c)) for o, c in bars], [(e, float(p)) for e, p in mids], BtcRules()
    )
    readings = [(moment, ref.reading(moment).state) for moment, _ in mids if moment >= EPOCH]
    return [[moment - EPOCH, state] for moment, state in _changes(readings)]  # type: ignore[operator]


def fx6_bars(symbol: str) -> list[Bar]:
    """The FX-6 rows of ``symbol`` as reference bars."""
    return [
        (
            int(str(r[0])),
            Decimal(str(r[1])),
            Decimal(str(r[2])),
            Decimal(str(r[3])),
            Decimal(str(r[4])),
        )
        for r in fx6_hourly()[symbol]
    ]


FX6_SYMBOLS: Final = ("AVAXUSDT", "BTCUSDT", "BTCUSD_PERP", "ETHUSDT", "SOLUSDT")


def regime_fx6(symbols: tuple[str, ...] = FX6_SYMBOLS) -> Json:
    """FX-6: per symbol, the transitions [at, change, group] and the primary at the last close."""
    result: Json = {}
    for symbol in symbols:
        bars = fx6_bars(symbol)
        series = Series(bars, HOUR_MS)
        machine = Machine()
        transitions: list[list[object]] = []
        hour = None
        for bar in bars:
            close = bar[0] + HOUR_MS
            hour = hour_reference(series, close)
            scores = labels(hour, None, RefContext(), close)
            proofs = evidence(scores, RefContext())
            steps = machine.step(close, groups(scores), fast=False, proofs=proofs)
            transitions += [list(row) for row in steps]
        result[symbol] = {
            "transitions": transitions,
            "primary": machine.primary(hour_known=hour is not None),
        }
    return result


def quarter_bars(day: str) -> list[Bar]:
    """The FX-4 BTCUSDT 1m closes grouped into complete 15m bars (open, high, low, close)."""
    rows = fx4_rows(day, "BTCUSDT")
    buckets: dict[int, list[Decimal]] = {}
    for row in rows:
        open_ms = int(str(row[0]))
        buckets.setdefault(open_ms - open_ms % QUARTER_MS, []).append(Decimal(str(row[1])))
    return [
        (start, closes[0], max(closes), min(closes), closes[-1])
        for start, closes in sorted(buckets.items())
        if len(closes) == QUARTER_MS // MINUTE_MS
    ]


def regime_fx4_stress(days: tuple[str, ...] = FX4_DAYS) -> Json:
    """FX-4: per day, the BTCUSDT STRESS transitions from 15m closes (1h indicators missing)."""
    result: Json = {}
    for day in days:
        bars = quarter_bars(day)
        series = Series(bars, QUARTER_MS)
        machine = Machine()
        transitions: list[list[object]] = []
        for bar in bars:
            close = bar[0] + QUARTER_MS
            moves = moves_reference(series, close)
            scores = labels(None, moves, RefContext(), close)
            members, proofs = groups(scores), evidence(scores, RefContext())
            if close % HOUR_MS == 0:
                slow = machine.step(close, members, fast=False, proofs=proofs)
                transitions += [list(row) for row in slow]
            quick = machine.step(close, members, fast=True, proofs=proofs)
            transitions += [list(row) for row in quick]
        result[day] = {"transitions": transitions, "primary": machine.primary(hour_known=False)}
    return result


EXPECTED_FILES: Final = {
    "surge_fx3_expected.json": ("SYNTHETIC (FX-3 shapes)", surge_fx3),
    "surge_fx4_expected.json": ("CAPTURED (FX-4 crash days)", surge_fx4),
    "btc_fx4_expected.json": ("CAPTURED (FX-4 crash days)", btc_fx4),
    "btc_fx3_expected.json": ("SYNTHETIC (FX-3 BTC_SHOCK)", btc_fx3),
    "regime_fx6_expected.json": ("CAPTURED (FX-6, P4 raw 1h klines)", regime_fx6),
    "regime_fx4_expected.json": ("CAPTURED (FX-4 crash days, 15m)", regime_fx4_stress),
}


def expected_document(name: str) -> Json:
    """The full document of one expected file (label, source, decisions, hash)."""
    label, build = EXPECTED_FILES[name]
    decisions = build()
    return {
        "label": label,
        "source": "tests/unit/scanner/oracles (independent references; never product output)",
        "decisions": decisions,
        "decision_hash": decision_hash(decisions),
    }


def write_expected() -> None:
    """Write every expected file (run by the lead's scratch tool, never by a test)."""
    for name in EXPECTED_FILES:
        text = json.dumps(expected_document(name), sort_keys=True, indent=1) + "\n"
        (DATA / name).write_text(text, encoding="utf-8")


def load_expected(name: str) -> Json:
    """One expected file."""
    document: Json = json.loads((DATA / name).read_text(encoding="utf-8"))
    return document
