"""Decimal reference for regime v1 (plan OP7 "Regime v1", K12, K13, LE8; law L10).

Independent of ``trader_domain.regime_v1``: indicators are recomputed at each close from the bar
list by index arithmetic (a 60-digit context, the log returns taken once per series), the labels
and groups are written out again from the rules, and the hysteresis machine is a separate small
state machine over plain dicts.

The rules restated:
  * 1h indicators at a close: the contiguous run of 1h bars ending with the hour that just closed,
    at least 169 bars. ER10 = |C - C[-10]| / sum |dC| over 10; Wilder ADX14 over the last 150 bars
    (seeds: sums of the first 14 TR, +DM, -DM; first ADX the mean of the first 14 DX); z24 = the
    sum of the last 24 log returns / (EWMA sigma, half-life 24, of the last <= 336 returns x
    sqrt 24); vol ratio = rms(last 24) / rms(last 168); Donchian 20 position (0.5 when flat).
  * 15m moves: the min and the max of the last 4 15m log returns, each / the rms of the 96 returns
    before them (101 contiguous 15m bars).
  * Label scores (ramps clamped to [0, 1]; a missing context fact adds 0 inside a label that also
    reads bars; a label read from one fact alone is None without it) and groups (the max of the
    known labels) as written in the plan hand-off; the quantum 1E-9 everywhere.
  * Evidence of a group at a close: its labels that are not None plus the facts its labels read
    that are present.
  * Hysteresis per group on its timeframe: enter after 3 consecutive closes >= 0.70; exit at a close
    <= 0.40 once active for 4 h, when the close's evidence includes everything the group had as
    evidence at any close since it entered; unknown holds. A flip is an exit of STRESS, EXPANSION,
    TREND_DOWN, TREND_UP or RANGE; more than 3 flips of one group in 7 days lock the scope for 7
    days: EXPANSION, TREND_DOWN, TREND_UP and RANGE are inactive and still for the whole lock,
    STRESS, EVENT and THIN go on; every count restarts at the lock and when it ends.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Final

HOUR_MS: Final = 3_600_000
QUARTER_MS: Final = 900_000
DAY_MS: Final = 86_400_000
Q: Final = Decimal("1E-9")
CTX: Final = Context(prec=60, rounding=ROUND_HALF_EVEN)
ORDER: Final = ("STRESS", "EVENT", "THIN", "EXPANSION", "TREND_DOWN", "TREND_UP", "RANGE")
FAST: Final = frozenset({"STRESS", "EVENT"})
KEPT_WHEN_LOCKED: Final = frozenset({"STRESS", "EVENT", "THIN"})
COUNTED: Final = frozenset({"STRESS", "EXPANSION", "TREND_DOWN", "TREND_UP", "RANGE"})
FACTS_READ: Final = {
    "PANIC": ("btc",), "CHAOTIC": ("spread",), "SHORT_SQUEEZE": ("forced_buy",),
    "LONG_SQUEEZE": ("forced_sell",), "LIQUIDITY_EXPANSION": ("volume_pct",),
    "LIQUIDITY_CONTRACTION": ("volume_pct",), "NEWS": ("event",), "POST_NEWS": ("event",),
}  # fmt: skip
TREND_LABELS: Final = (
    "STRONG_UPTREND", "UPTREND", "DOWNTREND", "STRONG_DOWNTREND", "RANGE", "LOW_VOLATILITY",
    "BREAKOUT", "HIGH_VOLATILITY",
)  # fmt: skip
GROUP_OF: Final = {
    "STRONG_UPTREND": "TREND_UP", "UPTREND": "TREND_UP", "DOWNTREND": "TREND_DOWN",
    "STRONG_DOWNTREND": "TREND_DOWN", "RANGE": "RANGE", "LOW_VOLATILITY": "RANGE",
    "BREAKOUT": "EXPANSION", "HIGH_VOLATILITY": "EXPANSION", "LIQUIDITY_EXPANSION": "EXPANSION",
    "PANIC": "STRESS", "CHAOTIC": "STRESS", "SHORT_SQUEEZE": "STRESS", "LONG_SQUEEZE": "STRESS",
    "NEWS": "EVENT", "POST_NEWS": "EVENT", "WEEKEND": "THIN", "LIQUIDITY_CONTRACTION": "THIN",
}  # fmt: skip

Bar = tuple[int, Decimal, Decimal, Decimal, Decimal]
"""(open_ms, open, high, low, close)."""


def q(value: Decimal) -> Decimal:
    """At the 1E-9 quantum."""
    return value.quantize(Q, rounding=ROUND_HALF_EVEN, context=CTX)


def ramp(value: Decimal | None, low: str, high: str) -> Decimal:
    """clamp((v - low) / (high - low)); a missing value is 0."""
    if value is None:
        return Decimal(0)
    with localcontext(CTX):
        share = (value - Decimal(low)) / (Decimal(high) - Decimal(low))
    return min(Decimal(1), max(Decimal(0), share))


def mean(*values: Decimal) -> Decimal:
    """The arithmetic mean."""
    with localcontext(CTX):
        return sum(values, Decimal(0)) / len(values)


@dataclass(frozen=True)
class Hour:
    """The reference 1h indicators."""

    er10: Decimal
    adx14: Decimal
    z24: Decimal
    position: Decimal
    ratio: Decimal


class Series:
    """One scope's bars of one timeframe, with the log return into each bar (None after a gap)."""

    def __init__(self, bars: Sequence[Bar], length_ms: int) -> None:
        """Index the bars and take every log return once."""
        self.bars = list(bars)
        self.length = length_ms
        self.index = {bar[0]: i for i, bar in enumerate(self.bars)}
        self.rets: list[Decimal | None] = [None]
        with localcontext(CTX):
            for prior, bar in zip(self.bars, self.bars[1:], strict=False):
                contiguous = bar[0] - prior[0] == length_ms
                self.rets.append((bar[4] / prior[4]).ln() if contiguous else None)

    def run(self, close_ms: int) -> tuple[int, int] | None:
        """(first, last) indexes of the contiguous run ending with the bar closing at close_ms."""
        last = self.index.get(close_ms - self.length)
        if last is None:
            return None
        first = last
        while first > 0 and self.rets[first] is not None:
            first -= 1
        return first, last


def hour_reference(series: Series, close_ms: int) -> Hour | None:
    """The reference 1h indicators at ``close_ms``."""
    span = series.run(close_ms)
    if span is None or span[1] - span[0] + 1 < 169:
        return None
    first, last = span
    bars = series.bars[first : last + 1]
    rets = [value for value in series.rets[first + 1 : last + 1] if value is not None]
    window = rets[-336:]
    with localcontext(CTX):
        decay = (-(Decimal(2).ln()) / 24).exp()
        weights = [decay**age for age in range(len(window))]
        sigma = (
            sum((w * r * r for w, r in zip(weights, reversed(window), strict=True)), Decimal(0))
            / sum(weights, Decimal(0))
        ).sqrt()
        long_rms = (sum((r * r for r in window[-168:]), Decimal(0)) / 168).sqrt()
        if q(sigma) == 0 or long_rms == 0:
            return None
        z24 = sum(window[-24:], Decimal(0)) / (sigma * Decimal(24).sqrt())
        short_rms = (sum((r * r for r in window[-24:]), Decimal(0)) / 24).sqrt()
        closes = [bar[4] for bar in bars]
        path = sum((abs(closes[-i] - closes[-i - 1]) for i in range(1, 11)), Decimal(0))
        er = abs(closes[-1] - closes[-11]) / path if path else Decimal(0)
        channel = bars[-20:]
        top = max(bar[2] for bar in channel)
        bottom = min(bar[3] for bar in channel)
        position = (closes[-1] - bottom) / (top - bottom) if top > bottom else Decimal("0.5")
        return Hour(q(er), q(adx(bars[-150:])), q(z24), q(position), q(short_rms / long_rms))


def adx(bars: Sequence[Bar]) -> Decimal:
    """Wilder's ADX14 of ``bars`` (at least 29)."""
    tr: list[Decimal] = []
    pdm: list[Decimal] = []
    mdm: list[Decimal] = []
    for i in range(1, len(bars)):
        _, _, high, low, _ = bars[i]
        _, _, prev_high, prev_low, prev_close = bars[i - 1]
        tr.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
        up, down = high - prev_high, prev_low - low
        pdm.append(up if up > down and up > 0 else Decimal(0))
        mdm.append(down if down > up and down > 0 else Decimal(0))
    n = Decimal(14)
    str_, spdm, smdm = (
        sum(tr[:14], Decimal(0)),
        sum(pdm[:14], Decimal(0)),
        sum(mdm[:14], Decimal(0)),
    )
    dxs: list[Decimal] = []
    for i in range(14, len(tr) + 1):
        if i > 14:
            str_ = str_ - str_ / n + tr[i - 1]
            spdm = spdm - spdm / n + pdm[i - 1]
            smdm = smdm - smdm / n + mdm[i - 1]
        if str_ == 0:
            dxs.append(Decimal(0))
            continue
        pdi, mdi = 100 * spdm / str_, 100 * smdm / str_
        dxs.append(100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi else Decimal(0))
    value = sum(dxs[:14], Decimal(0)) / n
    for dx in dxs[14:]:
        value = (value * 13 + dx) / n
    return value


def moves_reference(series: Series, close_ms: int) -> tuple[Decimal, Decimal] | None:
    """The reference 15m moves (low, high) at ``close_ms``."""
    span = series.run(close_ms)
    if span is None or span[1] - span[0] + 1 < 101:
        return None
    rets = [r for r in series.rets[span[1] - 99 : span[1] + 1] if r is not None]
    with localcontext(CTX):
        base = (sum((r * r for r in rets[:96]), Decimal(0)) / 96).sqrt()
        if not base:
            return None
        moves = [r / base for r in rets[96:]]
        return q(min(moves)), q(max(moves))


@dataclass(frozen=True)
class RefContext:
    """The reference context facts (strings for enums)."""

    btc: str | None = None
    forced_sell: Decimal | None = None
    forced_buy: Decimal | None = None
    spread: Decimal | None = None
    event: str | None = None
    volume_pct: Decimal | None = None


def weekend(close_ms: int) -> bool:
    """Saturday or Sunday (UTC) for the bar ending at close_ms."""
    return ((close_ms - 1) // DAY_MS + 3) % 7 >= 5


def labels(
    hour: Hour | None, moves: tuple[Decimal, Decimal] | None, ctx: RefContext, close_ms: int
) -> dict[str, Decimal | None]:
    """The label scores (None where a bar indicator is missing)."""
    out: dict[str, Decimal | None] = dict.fromkeys(TREND_LABELS)
    one = Decimal(1)
    if hour is not None:
        eff, strength = ramp(hour.er10, "0.15", "0.50"), ramp(hour.adx14, "15", "35")
        up, down = ramp(hour.z24, "0", "2"), ramp(-hour.z24, "0", "2")
        hi, lo = ramp(hour.position, "0.5", "1"), ramp(one - hour.position, "0.5", "1")
        out["STRONG_UPTREND"] = mean(eff, strength, ramp(hour.z24, "1", "3"), hi)
        out["UPTREND"] = mean(eff, strength, up, hi)
        out["DOWNTREND"] = mean(eff, strength, down, lo)
        out["STRONG_DOWNTREND"] = mean(eff, strength, ramp(-hour.z24, "1", "3"), lo)
        out["RANGE"] = mean(one - eff, one - strength, one - max(up, down))
        out["LOW_VOLATILITY"] = ramp(one - hour.ratio, "0", "0.4")
        out["BREAKOUT"] = mean(ramp(abs(hour.position - Decimal("0.5")), "0.4", "0.5"), eff)
        out["HIGH_VOLATILITY"] = ramp(hour.ratio, "1", "1.6")
    crash = ramp(-moves[0], "3", "6") if moves is not None else None
    spike = ramp(moves[1], "3", "6") if moves is not None else None
    shock = one if ctx.btc == "SHOCK_DOWN" else Decimal(0)
    out["PANIC"] = None if crash is None else max(crash, shock)
    out["CHAOTIC"] = (
        None
        if hour is None
        else max(
            mean(ramp(hour.ratio, "1.6", "2.5"), one - ramp(hour.er10, "0.15", "0.50")),
            ramp(ctx.spread, "2", "4"),
        )
    )
    out["SHORT_SQUEEZE"] = None if spike is None else mean(spike, ramp(ctx.forced_buy, "2", "5"))
    out["LONG_SQUEEZE"] = None if crash is None else mean(crash, ramp(ctx.forced_sell, "2", "5"))
    pct = ctx.volume_pct
    out["LIQUIDITY_EXPANSION"] = None if pct is None else ramp(pct, "0.8", "1")
    out["LIQUIDITY_CONTRACTION"] = None if pct is None else ramp(one - pct, "0.8", "1")
    zero = Decimal(0)
    out["NEWS"] = None if ctx.event is None else (one if ctx.event == "NEWS" else zero)
    out["POST_NEWS"] = None if ctx.event is None else (one if ctx.event == "POST_NEWS" else zero)
    out["WEEKEND"] = one if weekend(close_ms) else zero
    return {name: None if value is None else q(value) for name, value in out.items()}


def groups(scores: Mapping[str, Decimal | None]) -> dict[str, Decimal | None]:
    """Each group's membership: the max of its known labels."""
    result: dict[str, Decimal | None] = {}
    for group in ORDER:
        known = [v for name, v in scores.items() if GROUP_OF[name] == group and v is not None]
        result[group] = max(known) if known else None
    return result


def evidence(scores: Mapping[str, Decimal | None], ctx: RefContext) -> dict[str, frozenset[str]]:
    """Each group's evidence: its known labels and the present facts its labels read."""
    present = {
        "btc": ctx.btc, "forced_sell": ctx.forced_sell, "forced_buy": ctx.forced_buy,
        "spread": ctx.spread, "event": ctx.event, "volume_pct": ctx.volume_pct,
    }  # fmt: skip
    result: dict[str, frozenset[str]] = {}
    for group in ORDER:
        names: set[str] = set()
        for label, value in scores.items():
            if GROUP_OF[label] != group:
                continue
            if value is not None:
                names.add(label)
            names.update(
                f"fact:{fact}" for fact in FACTS_READ.get(label, ()) if present[fact] is not None
            )
        result[group] = frozenset(names)
    return result


@dataclass
class Machine:
    """The reference hysteresis of one scope."""

    active: dict[str, int | None] = field(default_factory=lambda: dict.fromkeys(ORDER))
    streak: dict[str, int] = field(default_factory=lambda: dict.fromkeys(ORDER, 0))
    exits: dict[str, list[int]] = field(default_factory=lambda: {g: [] for g in ORDER})
    seen: dict[str, set[str]] = field(default_factory=lambda: {g: set() for g in ORDER})
    locked_until: int | None = None

    def _clear(self, group: str) -> None:
        self.active[group] = None
        self.streak[group] = 0
        self.seen[group] = set()

    def step(
        self,
        close_ms: int,
        members: Mapping[str, Decimal | None],
        *,
        fast: bool,
        proofs: Mapping[str, frozenset[str]] | None = None,
    ) -> list[tuple[int, str, str]]:
        """Advance the groups of one timeframe; the transitions (at, change, group). ``proofs``
        None: memberships only (complete evidence)."""
        out: list[tuple[int, str, str]] = []
        if self.locked_until is not None and close_ms >= self.locked_until:
            self.locked_until = None
            self.exits = {g: [] for g in ORDER}
            out.append((close_ms, "UNLOCK", "UNKNOWN"))
        locked = self.locked_until is not None
        for group in ORDER:
            if (group in FAST) != fast or (locked and group not in KEPT_WHEN_LOCKED):
                continue
            value = members.get(group)
            since = self.active[group]
            now_seen = set() if proofs is None else set(proofs.get(group, frozenset()))
            if value is None:
                self.streak[group] = 0
            elif since is None:
                self.streak[group] = self.streak[group] + 1 if value >= Decimal("0.70") else 0
                if self.streak[group] >= 3:
                    self.active[group], self.streak[group] = close_ms, 0
                    self.seen[group] = now_seen
                    out.append((close_ms, "ENTER", group))
            elif (
                value <= Decimal("0.40")
                and close_ms - since >= 4 * HOUR_MS
                and (proofs is None or self.seen[group] <= now_seen)
            ):
                self._clear(group)
                if group in COUNTED:
                    self.exits[group].append(close_ms)
                out.append((close_ms, "EXIT", group))
            else:
                self.seen[group] |= now_seen
            self.exits[group] = [t for t in self.exits[group] if t > close_ms - 7 * DAY_MS]
        if not locked and any(len(times) > 3 for times in self.exits.values()):
            for group in ORDER:
                if group not in KEPT_WHEN_LOCKED:
                    self._clear(group)
            self.exits = {g: [] for g in ORDER}
            self.locked_until = close_ms + 7 * DAY_MS
            out.append((close_ms, "LOCK", "UNKNOWN"))
        return out

    def primary(self, *, hour_known: bool = True) -> str:
        """The published primary: UNKNOWN for the whole lock (LR-8 (a); what still runs is in
        ``running``); else the first active group in ORDER (without the 1h indicators only STRESS,
        EVENT or THIN), else UNKNOWN."""
        if self.locked_until is not None:
            return "UNKNOWN"
        first = next((group for group in ORDER if self.active[group] is not None), "UNKNOWN")
        if not hour_known and first not in {"STRESS", "EVENT", "THIN"}:
            return "UNKNOWN"
        return first

    def running(self) -> frozenset[str]:
        """The active groups (reported during a lock too: information, never the primary)."""
        return frozenset(group for group in ORDER if self.active[group] is not None)
