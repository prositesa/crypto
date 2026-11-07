"""Fraction reference for the hot-only flow features (plan OP7 "Hot-only"; law L10).

Each function restates its rule over the whole event list (no running state) with exact
Fractions; the product (``trader_domain.scan_features``) keeps windows and buckets incrementally.

  * trade-flow imbalance: (taker buy - taker sell) / (buy + sell) volume over (now - w, now];
  * OFI (Cont, Kukanov, Stoikov, L1): e_n from consecutive tops, dated at the newer top; the sum of
    e over (now - w, now] divided by the mean of (bid qty + ask qty) / 2 of the same tops;
  * VPIN: trades fill buckets of V in order (split across a boundary); sum |B - S| of the last n
    full buckets / (n V);
  * impact: for each second with an event, x = its signed taker quote volume and y = (the newest
    mid at its end / the newest mid before it - 1) x 1e4; the OLS slope over the seconds in
    [now_s - w, now_s);
  * book imbalance: weights 1 / (1 + d / h) with d the distance in bps from the mid of the best
    unflagged levels;
  * footprint at ``now``: windows of ``width`` s indexed by E; the window that ended last by
    ``now`` (the one before the window of ``now``, or of the last trade when ``now`` is earlier) is
    judged against the mean of the ``baseline`` windows before it (empty ones are zero), counted
    from the first trade's window; SELL_ABSORBED when its taker sells >= k x the mean and its low
    >= its first price, BUY_ABSORBED the mirror; NONE when it had no trade, without a full
    baseline, or otherwise.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Final

BPS: Final = 10_000


@dataclass(frozen=True)
class Trade:
    """One aggTrade: E, price, quantity, taker side BUY."""

    event_ms: int
    price: Fraction
    qty: Fraction
    taker_buy: bool


def trade_flow(trades: Sequence[Trade], now_ms: int, window_ms: int) -> Fraction | None:
    """The trade-flow imbalance."""
    kept = [t for t in trades if now_ms - window_ms < t.event_ms <= now_ms]
    total = sum((t.qty for t in kept), Fraction(0))
    if total == 0:
        return None
    signed = sum((t.qty if t.taker_buy else -t.qty for t in kept), Fraction(0))
    return signed / total


Top = tuple[int, Fraction, Fraction, Fraction, Fraction]
"""(E, bid, bid qty, ask, ask qty)."""


def ofi(tops: Sequence[Top], now_ms: int, window_ms: int) -> Fraction | None:
    """The normalised L1 order flow imbalance."""
    events: list[tuple[int, Fraction, Fraction]] = []
    for before, top in pairwise(tops):
        _, b0, bq0, a0, aq0 = before
        moment, b1, bq1, a1, aq1 = top
        e = Fraction(0)
        e += bq1 if b1 >= b0 else 0
        e -= bq0 if b1 <= b0 else 0
        e -= aq1 if a1 <= a0 else 0
        e += aq0 if a1 >= a0 else 0
        events.append((moment, e, (bq1 + aq1) / 2))
    kept = [event for event in events if now_ms - window_ms < event[0] <= now_ms]
    if not kept:
        return None
    depth = sum((event[2] for event in kept), Fraction(0)) / len(kept)
    if depth == 0:
        return None
    return sum((event[1] for event in kept), Fraction(0)) / depth


def vpin(trades: Sequence[Trade], bucket: Fraction, buckets: int) -> Fraction | None:
    """VPIN over the last ``buckets`` full buckets."""
    full: list[Fraction] = []
    buy = sell = Fraction(0)
    for trade in trades:
        left = trade.qty
        while left > 0:
            part = min(bucket - buy - sell, left)
            if trade.taker_buy:
                buy += part
            else:
                sell += part
            left -= part
            if buy + sell == bucket:
                full.append(abs(buy - sell))
                buy = sell = Fraction(0)
    if len(full) < buckets:
        return None
    return sum(full[-buckets:], Fraction(0)) / (buckets * bucket)


def impact(
    trades: Sequence[tuple[int, Fraction, bool]],
    mids: Sequence[tuple[int, Fraction]],
    now_ms: int,
    window_s: int,
) -> Fraction | None:
    """The OLS slope of the per-second mid change (bps) on the signed taker quote volume."""
    now_s = now_ms // 1000
    seconds = sorted({moment // 1000 for moment, _, _ in trades} | {m // 1000 for m, _ in mids})
    points: list[tuple[Fraction, Fraction]] = []
    for second in seconds:
        if not now_s - window_s <= second < now_s:
            continue
        x = sum(
            (quote if buy else -quote for moment, quote, buy in trades if moment // 1000 == second),
            Fraction(0),
        )
        end = [mid for moment, mid in mids if moment // 1000 <= second]
        before = [mid for moment, mid in mids if moment // 1000 < second]
        if not end or not before:
            continue
        points.append((x, (end[-1] / before[-1] - 1) * BPS))
    n = len(points)
    if n < 3:
        return None
    sx = sum((p[0] for p in points), Fraction(0))
    sy = sum((p[1] for p in points), Fraction(0))
    sxy = sum((p[0] * p[1] for p in points), Fraction(0))
    sxx = sum((p[0] * p[0] for p in points), Fraction(0))
    denominator = n * sxx - sx * sx
    return None if denominator == 0 else (n * sxy - sx * sy) / denominator


def book_imbalance(
    bids: Sequence[tuple[Fraction, Fraction]],
    asks: Sequence[tuple[Fraction, Fraction]],
    half_bps: Fraction,
    flagged: frozenset[Fraction] = frozenset(),
) -> Fraction | None:
    """The distance-weighted depth imbalance."""
    kept_b = [level for level in bids if level[0] not in flagged]
    kept_a = [level for level in asks if level[0] not in flagged]
    if not kept_b or not kept_a:
        return None
    mid = (kept_b[0][0] + kept_a[0][0]) / 2

    def side(levels: list[tuple[Fraction, Fraction]]) -> Fraction:
        return sum(
            (qty / (1 + abs(p - mid) / mid * BPS / half_bps) for p, qty in levels), Fraction(0)
        )

    b, a = side(kept_b), side(kept_a)
    return None if b + a == 0 else (b - a) / (b + a)


def footprint(
    trades: Sequence[Trade], width_s: int, baseline: int, multiple: Fraction, now_ms: int
) -> str:
    """The flag of the window that ended last by ``now_ms``."""
    if not trades:
        return "NONE"
    width = width_s * 1000
    first_index = trades[0].event_ms // width
    judged = max(now_ms, trades[-1].event_ms) // width - 1
    if not any(t.event_ms // width == judged for t in trades):
        return "NONE"
    if judged - first_index < baseline:
        return "NONE"

    def volume(index: int, *, buy: bool) -> Fraction:
        return sum(
            (t.qty for t in trades if t.event_ms // width == index and t.taker_buy == buy),
            Fraction(0),
        )

    history = range(judged - baseline, judged)
    normal_buy = sum((volume(i, buy=True) for i in history), Fraction(0)) / baseline
    normal_sell = sum((volume(i, buy=False) for i in history), Fraction(0)) / baseline
    inside = [t for t in trades if t.event_ms // width == judged]
    first, low, high = inside[0].price, min(t.price for t in inside), max(t.price for t in inside)
    if normal_sell > 0 and volume(judged, buy=False) >= multiple * normal_sell and low >= first:
        return "SELL_ABSORBED"
    if normal_buy > 0 and volume(judged, buy=True) >= multiple * normal_buy and high <= first:
        return "BUY_ABSORBED"
    return "NONE"
