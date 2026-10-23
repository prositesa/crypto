"""Ranking of the universe scan: the attention score, the shortlist, the hot set and the brain
candidates (L0).

"Of all the pairs, which deserve a closer look now, which get the hot streams, and which few go to
the brains this cycle?" Exact arithmetic (``Fraction`` and ``Decimal``), sorted iteration, ties
broken by the symbol string; no balance, bench, target or PnL input exists in any signature.

* ``attention_score``: the M§15 components (``AttentionComponent``: EV, RR, liquidity, volatility,
  regime, execution quality, setup history, funding, OI, volume, correlation, current exposure,
  probability of invalidation), each a ``Decimal`` in [0, 1] oriented "higher is better", or a
  ``FeatureState`` that says why it is missing. ``score = sum(w_i c_i over the PRESENT components) /
  sum(w_i over ALL components)``: a missing component adds 0 and is flagged, never imputed and
  never renormalised away, so INSUFFICIENT_DATA can never raise a score (SP-8). The score is
  UNCALIBRATED and is not a probability.
* ``scan_components``: the scout's scan-grade components (volatility from ``|z_60|``, volume from
  ``VR_60``, liquidity from the 24 h quote volume, funding from ``|r|``, OI from the 1 h change),
  the others MISSING (core's OppEngine fills them); a row that is not fresh gives STALE for every
  component, so a stale row is never ranked as fresh. UNCALIBRATED ramps, written out below.
* ``rank`` (score descending, then symbol) and ``shortlist`` (the eligible pairs only, top n).
* ``select_hot`` (plan 4.1): pins (BTCUSDT, ETHUSDT, every position, every admitted plan, the
  watch symbols) are always hot and never shed, even when not eligible; an eligible pair enters on
  an alarm or after ``enter_after_ms`` in the top ``rank_enter``, and leaves after
  ``leave_after_ms`` outside the top ``rank_leave`` with no plan and no position, at once when it
  is no longer eligible or its TradFi session closes. When full, an entrant (alarms first, then
  rank, then symbol) evicts the worst evictable member (unranked worst, then the largest rank, then
  symbol) only if it is an alarm or ranks strictly better; never a pin, a symbol with a plan or a
  position. Family limits: crypto at least ``crypto_min`` as a reserve (a non-crypto entrant cannot
  evict crypto below it), TradFi at most ``tradfi_max`` and only while its session is open, COIN-M
  at most ``coinm_max``, quarterly at most ``quarterly_max``; pins count toward the totals but are
  never removed for them. Churn: at most ``max_adds_per_s`` additions in any 1000 ms, pins first.
  At most ``max_streams`` streams per connection (``max_symbols x streams_per_symbol``, checked on
  the configuration).
* ``brain_candidates``: a deficit round-robin over the families that have an admissible candidate
  this cycle, with the weights renormalised over them (the unused share rolls over); each round
  adds every active family's share first and then serves them by deficit, largest first (ties in
  family order). A family's deficit carries across cycles while it has an admissible candidate at
  the start of the cycle, even when the sector cap of this pack blocks it, and resets to 0 when it
  has none (so a quarterly behind the crypto perpetuals of its own sector is owed, not dropped).
  Filters:
  one row per symbol (the best admissible), the TradFi session, a family whose margin asset has no
  available balance consumes no quota, the BTC veto against the side (``btc_vetoes_entry``; UNKNOWN
  vetoes both sides), no repeat of a symbol on the same side within ``dedupe_ms`` (a side flip
  passes), at most ``sector_cap`` per sector (underlyingSubType) per pack, at most ``per_cycle``
  picks and, when set, ``per_day`` picks per UTC day. Within a family: score descending, then
  symbol.

Owner document: .cache/p10-design/PLAN.md (Phases 10-11, 2026-10-15), section 4.1 (hot membership,
    quotas, churn), K16 (two lists), 4.2 (scan_rank.py), task OP7 (Ranking) and OP9 (keys
    scan.candidates.*), law L7 (ties by symbol); master-prompt M§15; the reference oracle
    .cache/p10-design/oracles/ranker.py (lane P0-5) and its readings R1 to R8.
Filled in: Phase 10 Lane E (task OP7, L0 part), 2026-10-23. Decisions taken here (each recorded in
    the hand-off): a symbol without a known family is never a non-pin entrant (the oracle took
    crypto); a skip is recorded only for an entrant that qualified; a member that left gets a fresh
    ``out_since`` if it comes back; the BTC UNKNOWN veto; ``per_day`` optional (the brain's call
    budget is the authority); the scan-grade component ramps; the round-robin serves the largest
    deficit first and keeps the deficit of a family the sector cap blocked (a property test found
    the oracle's draft reading starving a family that shares the sector of the first family).

Pure L0: no I/O, no clock, no randomness.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.btc_state import BtcReading, btc_vetoes_entry
from trader_domain.exchange_models import PositionDirection
from trader_domain.scan_features import (
    KlineFeatures,
    MarkFeatures,
    OpenInterestChange,
    TickerFeatures,
    scan_log,
)
from trader_domain.scan_vocab import (
    FeatureState,
    ScanFamily,
    ShortlistAction,
    ShortlistReason,
    ValueLabel,
    shortlist_change_id_of,
)

SCORE_QUANTUM: Final = Decimal("1E-9")
SECOND_MS: Final = 1000
DAY_MS: Final = 86_400_000
BTC_ASSET: Final = "BTC"
UNRANKED: Final = 2**62
"""The rank of a symbol that is not in the ranking: worse than every rank."""
LN10: Final = 2.302585092994046
"""``ln 10`` correctly rounded to a double."""

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)


# ---------------------------------------------------------------------------------------------
# The attention score
# ---------------------------------------------------------------------------------------------


class AttentionComponent(StrEnum):
    """The M§15 ranking components, in M§15 order."""

    EV = "EV"
    RR = "RR"
    LIQUIDITY = "LIQUIDITY"
    VOLATILITY = "VOLATILITY"
    REGIME = "REGIME"
    EXEC_QUALITY = "EXEC_QUALITY"
    SETUP_HISTORY = "SETUP_HISTORY"
    FUNDING = "FUNDING"
    OI = "OI"
    VOLUME = "VOLUME"
    CORRELATION = "CORRELATION"
    EXPOSURE = "EXPOSURE"
    INVALIDATION = "INVALIDATION"


DEFAULT_ATTENTION_WEIGHTS: Final = MappingProxyType(dict.fromkeys(AttentionComponent, Decimal(1)))
"""Equal weights (UNCALIBRATED; scan.score.* ParamSpecs replace them at OP12)."""

ComponentValue = Decimal | FeatureState
"""A component: a Decimal in [0, 1], or the state that says why it is missing."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AttentionScore:
    """The attention score in [0, 1] (exact) and the components that were missing, with why."""

    value: Fraction
    missing: tuple[tuple[AttentionComponent, FeatureState], ...]
    label: ValueLabel = ValueLabel.UNCALIBRATED

    @property
    def display(self) -> Decimal:
        """The score at 1E-9 (for records and views; ranking uses the exact value)."""
        with localcontext(_CTX):
            text = Decimal(self.value.numerator) / Decimal(self.value.denominator)
        return text.quantize(SCORE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _weights(weights: Mapping[AttentionComponent, Decimal]) -> dict[AttentionComponent, Fraction]:
    if set(weights) != set(AttentionComponent):
        raise ValueError("weights must name every component exactly")
    result: dict[AttentionComponent, Fraction] = {}
    for component in AttentionComponent:
        weight: object = weights[component]
        if not isinstance(weight, Decimal) or not weight.is_finite() or weight < 0:
            raise ValueError("a weight is a finite Decimal of at least zero")
        result[component] = Fraction(weight)
    if sum(result.values(), _ZERO) <= 0:
        raise ValueError("the weights must have a positive total")
    return result


def attention_score(
    components: Mapping[AttentionComponent, ComponentValue],
    weights: Mapping[AttentionComponent, Decimal] = DEFAULT_ATTENTION_WEIGHTS,
) -> AttentionScore:
    """The attention score of one pair (see the module docstring).

    A component absent from ``components`` is MISSING.

    Raises:
        TypeError: a key is not an ``AttentionComponent`` (a bench, balance or target field cannot
            enter).
        ValueError: a value is not a Decimal in [0, 1] or a state other than OK; or the weights
            are not every component with a positive total.
    """
    exact = _weights(weights)
    for key in components:
        if not isinstance(key, AttentionComponent):
            raise TypeError("a component key is not an AttentionComponent")
    total = _ZERO
    missing: list[tuple[AttentionComponent, FeatureState]] = []
    for component in AttentionComponent:
        value: object = components.get(component, FeatureState.MISSING)
        if isinstance(value, FeatureState):
            if value is FeatureState.OK:
                raise ValueError("OK is not a missing state: give the value")
            missing.append((component, value))
            continue
        if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value <= 1:
            raise ValueError("a component is a Decimal in [0, 1]")
        total += exact[component] * Fraction(value)
    return AttentionScore(value=total / sum(exact.values(), _ZERO), missing=tuple(missing))


def rank(scores: Mapping[str, AttentionScore]) -> tuple[str, ...]:
    """The symbols by score descending, then symbol ascending (rank 1 first)."""
    return tuple(sorted(scores, key=lambda symbol: (-scores[symbol].value, symbol)))


def shortlist(
    scores: Mapping[str, AttentionScore], eligible: frozenset[str], top_n: int
) -> tuple[str, ...]:
    """The best ``top_n`` ELIGIBLE symbols by ``rank``.

    Raises:
        ValueError: ``top_n`` is not an integer of at least 0.
    """
    if type(top_n) is not int or top_n < 0:
        raise ValueError("top_n must be an integer of at least 0")
    ranked = rank({symbol: score for symbol, score in scores.items() if symbol in eligible})
    return ranked[:top_n]


def _ramp_component(value: float, low: float, high: float) -> Decimal:
    share = min(1.0, max(0.0, (value - low) / (high - low)))
    return Decimal(share).quantize(SCORE_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


VOLATILITY_FULL_Z: Final = 6.0
"""|z_60| at which the volatility component is 1 (the alarm level, UNCALIBRATED)."""
VOLUME_RAMP: Final = (1.0, 5.0)
"""VR_60 from 1 (normal) to 5 (the alarm level) maps onto [0, 1] (UNCALIBRATED)."""
LIQUIDITY_DECADES: Final = (6.0, 9.0)
"""log10 of the 24 h quote volume: 1 M -> 0, 1 B -> 1 (UNCALIBRATED)."""
FUNDING_FULL_RATE: Final = 0.001
"""|funding rate| at which the funding component is 1 (0.1 % a period, UNCALIBRATED)."""
OI_FULL_CHANGE: Final = 0.05
"""|1 h open-interest change| at which the OI component is 1 (5 %, UNCALIBRATED)."""


def scan_components(
    features: KlineFeatures | None,
    *,
    fresh: bool,
    ticker: TickerFeatures | None = None,
    mark: MarkFeatures | None = None,
    open_interest: OpenInterestChange | None = None,
) -> Mapping[AttentionComponent, ComponentValue]:
    """The scout's scan-grade components of one pair; the rest are MISSING.

    A row that is not ``fresh`` gives STALE for every scan component (M10-25).
    """
    scan = (
        AttentionComponent.VOLATILITY,
        AttentionComponent.VOLUME,
        AttentionComponent.LIQUIDITY,
        AttentionComponent.FUNDING,
        AttentionComponent.OI,
    )
    result: dict[AttentionComponent, ComponentValue] = dict.fromkeys(
        AttentionComponent, FeatureState.MISSING
    )
    if not fresh:
        result.update(dict.fromkeys(scan, FeatureState.STALE))
        return MappingProxyType(result)
    insufficient = FeatureState.INSUFFICIENT_DATA
    if features is not None:
        result[AttentionComponent.VOLATILITY] = (
            insufficient
            if features.z_60 is None
            else _ramp_component(abs(features.z_60), 0.0, VOLATILITY_FULL_Z)
        )
        result[AttentionComponent.VOLUME] = (
            insufficient
            if features.vr_60 is None
            else _ramp_component(features.vr_60, *VOLUME_RAMP)
        )
    if ticker is not None and ticker.quote_volume_24h > 0:
        decades = scan_log(ticker.quote_volume_24h) / LN10
        result[AttentionComponent.LIQUIDITY] = _ramp_component(decades, *LIQUIDITY_DECADES)
    if mark is not None:
        result[AttentionComponent.FUNDING] = _ramp_component(
            abs(mark.funding_rate), 0.0, FUNDING_FULL_RATE
        )
    if open_interest is not None:
        result[AttentionComponent.OI] = (
            insufficient
            if open_interest.change_1h is None
            else _ramp_component(abs(open_interest.change_1h), 0.0, OI_FULL_CHANGE)
        )
    return MappingProxyType(result)


# ---------------------------------------------------------------------------------------------
# The hot set
# ---------------------------------------------------------------------------------------------


def _whole(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class HotConfig:
    """The hot-set parameters (plan 4.1; ``hot.*`` keys)."""

    max_symbols: int = 40
    rank_enter: int = 30
    rank_leave: int = 60
    enter_after_ms: int = 3_000
    leave_after_ms: int = 120_000
    max_adds_per_s: int = 4
    alarm_enter: bool = True
    crypto_min: int = 14
    tradfi_max: int = 6
    coinm_max: int = 2
    quarterly_max: int = 2
    streams_per_symbol: int = 4
    """bookTicker, depth20@100ms, aggTrade and kline_1m per hot symbol (plan 4.1 tier H)."""
    max_streams: int = 900
    """Binance's limit of streams on one connection (SP-5)."""

    def __post_init__(self) -> None:
        """Refuse a value out of range or a set that would exceed the stream limit."""
        for name in (
            "max_symbols", "rank_enter", "rank_leave", "max_adds_per_s", "streams_per_symbol",
            "max_streams",
        ):  # fmt: skip
            _whole(getattr(self, name), name, 1)
        for name in (
            "enter_after_ms", "leave_after_ms", "crypto_min", "tradfi_max", "coinm_max",
            "quarterly_max",
        ):  # fmt: skip
            _whole(getattr(self, name), name)
        if type(self.alarm_enter) is not bool:
            raise ValueError("alarm_enter must be a bool")
        if self.rank_enter > self.rank_leave:
            raise ValueError("rank_enter lies at or above rank_leave")
        if self.crypto_min > self.max_symbols:
            raise ValueError("crypto_min exceeds max_symbols")
        if self.max_symbols * self.streams_per_symbol > self.max_streams:
            raise ValueError("max_symbols x streams_per_symbol exceeds max_streams")

    def family_cap(self, family: ScanFamily | None) -> int | None:
        """The family maximum (TradFi, COIN-M, quarterly), None for crypto or no family."""
        caps = {
            ScanFamily.TRADFI: self.tradfi_max,
            ScanFamily.COINM: self.coinm_max,
            ScanFamily.QUARTERLY: self.quarterly_max,
        }
        return caps.get(family) if family is not None else None


@dataclass(frozen=True, slots=True, kw_only=True)
class HotInputs:
    """What one ``select_hot`` evaluation sees."""

    ranking: tuple[str, ...]
    """Symbols best first (the scan's ranking; unranked symbols are worse than every rank)."""
    families: Mapping[str, ScanFamily]
    eligible: frozenset[str]
    """Not excluded, frozen, quarantined, manual-locked, in cooldown or in a closed session."""
    pins: frozenset[str]
    alarms: frozenset[str]
    engaged: frozenset[str]
    """Symbols with an admitted plan or a position: never removed."""
    tradfi_open: frozenset[str]
    """TradFi symbols whose session is open now."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HotSetState:
    """The hot set and the timers of its rules."""

    members: frozenset[str] = frozenset()
    top_since: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    out_since: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    recent_adds: tuple[int, ...] = ()
    last_ms: int = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class ShortlistChange:
    """One change of the hot set (the SHORTLIST_CHANGED record)."""

    change_id: str
    as_of_ms: int
    symbol: str
    action: ShortlistAction
    reason: ShortlistReason


@dataclass(frozen=True, slots=True, kw_only=True)
class HotSelection:
    """The result of one evaluation: the new state and its changes in decision order."""

    state: HotSetState
    changes: tuple[ShortlistChange, ...]

    def symbols(self, action: ShortlistAction) -> tuple[str, ...]:
        """The symbols of the changes of one action, in decision order."""
        return tuple(change.symbol for change in self.changes if change.action is action)


class _HotRun:
    """One ``select_hot`` evaluation in progress (mutable working copy)."""

    def __init__(self, state: HotSetState, config: HotConfig, inputs: HotInputs, now: int) -> None:
        self.config = config
        self.inputs = inputs
        self.now = now
        self.members = set(state.members)
        self.position = {symbol: index + 1 for index, symbol in enumerate(inputs.ranking)}
        self.unranked = UNRANKED
        self.top_since = dict(state.top_since)
        self.out_since = dict(state.out_since)
        self.recent_adds = [moment for moment in state.recent_adds if now - moment < SECOND_MS]
        self.changes: list[ShortlistChange] = []

    def rank_of(self, symbol: str) -> int:
        return self.position.get(symbol, self.unranked)

    def note(self, symbol: str, action: ShortlistAction, reason: ShortlistReason) -> None:
        self.changes.append(
            ShortlistChange(
                change_id=shortlist_change_id_of(self.now, symbol, action, reason),
                as_of_ms=self.now,
                symbol=symbol,
                action=action,
                reason=reason,
            )
        )

    def family_count(self, family: ScanFamily) -> int:
        return sum(1 for symbol in self.members if self.inputs.families.get(symbol) is family)

    def timers(self) -> None:
        enter, leave = self.config.rank_enter, self.config.rank_leave
        for symbol in sorted(set(self.top_since) | set(self.inputs.ranking)):
            if self.rank_of(symbol) <= enter:
                self.top_since.setdefault(symbol, self.now)
            else:
                self.top_since.pop(symbol, None)
        for symbol in sorted(self.members | set(self.out_since)):
            if symbol in self.members and self.rank_of(symbol) > leave:
                self.out_since.setdefault(symbol, self.now)
            else:
                self.out_since.pop(symbol, None)

    def removals(self) -> None:
        protected = self.inputs.pins | self.inputs.engaged
        for symbol in sorted(self.members - protected):
            family = self.inputs.families.get(symbol)
            reason = None
            if symbol not in self.inputs.eligible or family is None:
                reason = ShortlistReason.INELIGIBLE
            elif family is ScanFamily.TRADFI and symbol not in self.inputs.tradfi_open:
                reason = ShortlistReason.SESSION_CLOSED
            elif (
                symbol in self.out_since
                and self.now - self.out_since[symbol] >= self.config.leave_after_ms
            ):
                reason = ShortlistReason.OUT_OF_TOP
            if reason is not None:
                self.members.discard(symbol)
                self.out_since.pop(symbol, None)
                self.note(symbol, ShortlistAction.REMOVED, reason)

    def entrants(self) -> list[tuple[str, bool]]:
        """The queue: missing pins (sorted), then qualified entrants (alarms, rank, symbol)."""
        queue = [(pin, True) for pin in sorted(self.inputs.pins - self.members)]
        ranked = set(self.inputs.ranking)
        candidates = [*self.inputs.ranking, *sorted(self.inputs.alarms - ranked)]
        qualified: list[tuple[int, int, str]] = []
        for symbol in candidates:
            if symbol in self.members or symbol in self.inputs.pins:
                continue
            if symbol not in self.inputs.eligible:
                continue
            alarm = self.config.alarm_enter and symbol in self.inputs.alarms
            since = self.top_since.get(symbol)
            held = since is not None and self.now - since >= self.config.enter_after_ms
            if not (alarm or held):
                continue
            family = self.inputs.families.get(symbol)
            if family is None:
                self.note(symbol, ShortlistAction.SKIPPED, ShortlistReason.INELIGIBLE)
            elif family is ScanFamily.TRADFI and symbol not in self.inputs.tradfi_open:
                self.note(symbol, ShortlistAction.SKIPPED, ShortlistReason.SESSION_CLOSED)
            else:
                qualified.append((0 if alarm else 1, self.rank_of(symbol), symbol))
        return queue + [(symbol, False) for _, _, symbol in sorted(qualified)]

    def victim(self, family: ScanFamily | None, *, alarm: bool, entrant_rank: int) -> str | None:
        protected = self.inputs.pins | self.inputs.engaged
        ordered = sorted(self.members - protected, key=lambda s: (-self.rank_of(s), s))
        crypto = ScanFamily.CRYPTO
        for candidate in ordered:
            candidate_family = self.inputs.families.get(candidate)
            reserve = self.family_count(crypto) <= self.config.crypto_min
            if candidate_family is crypto and family is not crypto and reserve:
                continue
            if alarm or entrant_rank < self.rank_of(candidate):
                return candidate
            return None
        return None

    def admit(self, symbol: str, *, pin: bool) -> None:
        if len(self.recent_adds) >= self.config.max_adds_per_s:
            self.note(symbol, ShortlistAction.SKIPPED, ShortlistReason.CHURN)
            return
        family = self.inputs.families.get(symbol)
        alarm = self.config.alarm_enter and symbol in self.inputs.alarms
        if not pin:
            cap = self.config.family_cap(family)
            if cap is not None and family is not None and self.family_count(family) >= cap:
                self.note(symbol, ShortlistAction.SKIPPED, ShortlistReason.FAMILY_MAX)
                return
            if len(self.members) >= self.config.max_symbols:
                victim = self.victim(family, alarm=alarm, entrant_rank=self.rank_of(symbol))
                if victim is None:
                    self.note(symbol, ShortlistAction.SKIPPED, ShortlistReason.FULL)
                    return
                self.members.discard(victim)
                self.out_since.pop(victim, None)
                self.note(victim, ShortlistAction.REMOVED, ShortlistReason.EVICTED)
        self.members.add(symbol)
        self.recent_adds.append(self.now)
        reason = ShortlistReason.PIN if pin else ShortlistReason.TOP_RANK
        if not pin and alarm:
            reason = ShortlistReason.ALARM
        self.note(symbol, ShortlistAction.ADDED, reason)

    def result(self) -> HotSelection:
        return HotSelection(
            state=HotSetState(
                members=frozenset(self.members),
                top_since=MappingProxyType(dict(sorted(self.top_since.items()))),
                out_since=MappingProxyType(dict(sorted(self.out_since.items()))),
                recent_adds=tuple(self.recent_adds),
                last_ms=self.now,
            ),
            changes=tuple(self.changes),
        )


def select_hot(
    state: HotSetState, config: HotConfig, now_ms: int, inputs: HotInputs
) -> HotSelection:
    """One evaluation of the hot set at ``now_ms`` (see the module docstring).

    Raises:
        ValueError: ``now_ms`` is earlier than the previous evaluation.
    """
    now = _whole(now_ms, "now_ms")
    if now < state.last_ms:
        raise ValueError("evaluations must be in time order")
    run = _HotRun(state, config, inputs, now)
    run.timers()
    run.removals()
    for symbol, pin in run.entrants():
        run.admit(symbol, pin=pin)
    return run.result()


# ---------------------------------------------------------------------------------------------
# Brain candidates
# ---------------------------------------------------------------------------------------------


FAMILY_ORDER: Final = (ScanFamily.CRYPTO, ScanFamily.TRADFI, ScanFamily.COINM, ScanFamily.QUARTERLY)
DEFAULT_FAMILY_WEIGHTS: Final = MappingProxyType(
    {
        ScanFamily.CRYPTO: Fraction(6, 10),
        ScanFamily.TRADFI: Fraction(25, 100),
        ScanFamily.COINM: Fraction(1, 10),
        ScanFamily.QUARTERLY: Fraction(5, 100),
    }
)
"""OP7: crypto 0.6, TradFi 0.25 (session open), COIN-M 0.1, quarterly 0.05."""
MAX_PER_CYCLE: Final = 8
"""OP9: scan.candidates.per_cycle 1..8 (at most ai.early.symbols)."""


class CandidateSkip(StrEnum):
    """Why a candidate row was not picked."""

    SESSION_CLOSED = "SESSION_CLOSED"
    MARGIN_ASSET_EMPTY = "MARGIN_ASSET_EMPTY"
    """Its family's margin asset has no available balance: it consumes no quota."""
    BTC_VETO = "BTC_VETO"
    DEDUPE = "DEDUPE"
    SECTOR_CAP = "SECTOR_CAP"
    QUOTA = "QUOTA"
    """Admissible, but the cycle's or the day's picks were used up."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateRow:
    """One candidate: a symbol, a side and its score, with the facts the filters need."""

    symbol: str
    side: PositionDirection
    score: Fraction
    family: ScanFamily
    sector: str
    """underlyingSubType (a pack holds at most ``sector_cap`` of one)."""
    base_asset: str

    def __post_init__(self) -> None:
        """Refuse a row the filters cannot judge."""
        if self.side is not PositionDirection.LONG and self.side is not PositionDirection.SHORT:
            raise ValueError("side is LONG or SHORT")
        score: object = self.score
        if not isinstance(score, Fraction) or score < 0:
            raise ValueError("score is a Fraction of at least zero")
        family: object = self.family
        if not isinstance(family, ScanFamily):
            raise TypeError("family must be a ScanFamily")
        for name in ("symbol", "sector", "base_asset"):
            text: object = getattr(self, name)
            if not isinstance(text, str) or not text:
                raise ValueError(f"{name} must be a non-empty string")


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateConfig:
    """The candidate parameters (OP9 keys scan.candidates.*)."""

    per_cycle: int = 3
    per_day: int | None = None
    sector_cap: int = 2
    dedupe_ms: int = 3_600_000
    family_weights: Mapping[ScanFamily, Fraction] = DEFAULT_FAMILY_WEIGHTS

    def __post_init__(self) -> None:
        """Refuse a value out of range."""
        if _whole(self.per_cycle, "per_cycle", 1) > MAX_PER_CYCLE:
            raise ValueError("per_cycle lies in 1..8")
        if self.per_day is not None:
            _whole(self.per_day, "per_day")
        _whole(self.sector_cap, "sector_cap", 1)
        _whole(self.dedupe_ms, "dedupe_ms")
        if set(self.family_weights) != set(ScanFamily):
            raise ValueError("family_weights must name every family")
        for weight in self.family_weights.values():
            value: object = weight
            if not isinstance(value, Fraction) or value < 0:
                raise ValueError("a family weight is a Fraction of at least zero")


def _zero_deficits() -> Mapping[ScanFamily, Fraction]:
    return MappingProxyType(dict.fromkeys(FAMILY_ORDER, _ZERO))


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateState:
    """The round-robin deficits, the last send per symbol and the day's count."""

    deficits: Mapping[ScanFamily, Fraction] = field(default_factory=_zero_deficits)
    last_sent: Mapping[str, tuple[int, PositionDirection]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    day: int = -1
    sent_today: int = 0
    last_ms: int = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidatePicks:
    """The picks of one cycle in pick order, the skips with their reasons, and the new state."""

    state: CandidateState
    picked: tuple[CandidateRow, ...]
    skipped: tuple[tuple[str, PositionDirection, CandidateSkip], ...]


def _admission(
    row: CandidateRow,
    state: CandidateState,
    config: CandidateConfig,
    now_ms: int,
    checks: tuple[BtcReading, bool, frozenset[ScanFamily]],
) -> CandidateSkip | None:
    btc, tradfi_open, empty_margin = checks
    if row.family is ScanFamily.TRADFI and not tradfi_open:
        return CandidateSkip.SESSION_CLOSED
    if row.family in empty_margin:
        return CandidateSkip.MARGIN_ASSET_EMPTY
    if btc_vetoes_entry(btc, is_btc=row.base_asset == BTC_ASSET, side=row.side):
        return CandidateSkip.BTC_VETO
    previous = state.last_sent.get(row.symbol)
    if previous is not None and now_ms - previous[0] < config.dedupe_ms and previous[1] is row.side:
        return CandidateSkip.DEDUPE
    return None


def brain_candidates(
    state: CandidateState,
    config: CandidateConfig,
    now_ms: int,
    rows: Iterable[CandidateRow],
    *,
    btc: BtcReading,
    tradfi_open: bool,
    empty_margin_families: frozenset[ScanFamily] = frozenset(),
) -> CandidatePicks:
    """The brain candidates of one cycle (see the module docstring).

    Raises:
        ValueError: ``now_ms`` is earlier than the previous cycle.
    """
    now = _whole(now_ms, "now_ms")
    if now < state.last_ms:
        raise ValueError("cycles must be in time order")
    day = now // DAY_MS
    sent_today = state.sent_today if day == state.day else 0
    budget = config.per_cycle
    if config.per_day is not None:
        budget = max(0, min(budget, config.per_day - sent_today))
    queues: dict[ScanFamily, list[CandidateRow]] = {family: [] for family in FAMILY_ORDER}
    skipped: list[tuple[str, PositionDirection, CandidateSkip]] = []
    chosen: set[str] = set()
    checks = (btc, tradfi_open, empty_margin_families)
    for row in sorted(rows, key=lambda r: (-r.score, r.symbol, r.side.value)):
        if row.symbol in chosen:
            continue
        reason = _admission(row, state, config, now, checks)
        if reason is not None:
            skipped.append((row.symbol, row.side, reason))
            continue
        chosen.add(row.symbol)
        queues[row.family].append(row)
    picked = _round_robin(queues, state, config, budget, skipped)
    last_sent = {
        symbol: sent for symbol, sent in state.last_sent.items() if now - sent[0] < config.dedupe_ms
    }
    last_sent.update({row.symbol: (now, row.side) for row in picked[0]})
    return CandidatePicks(
        state=CandidateState(
            deficits=MappingProxyType(picked[1]),
            last_sent=MappingProxyType(dict(sorted(last_sent.items()))),
            day=day,
            sent_today=sent_today + len(picked[0]),
            last_ms=now,
        ),
        picked=picked[0],
        skipped=tuple(skipped),
    )


def _round_robin(
    queues: dict[ScanFamily, list[CandidateRow]],
    state: CandidateState,
    config: CandidateConfig,
    budget: int,
    skipped: list[tuple[str, PositionDirection, CandidateSkip]],
) -> tuple[tuple[CandidateRow, ...], dict[ScanFamily, Fraction]]:
    deficits = {
        family: state.deficits.get(family, _ZERO) if queues[family] else _ZERO
        for family in FAMILY_ORDER
    }
    sectors: dict[str, int] = {}
    picked: list[CandidateRow] = []

    def head(family: ScanFamily) -> CandidateRow | None:
        queue = queues[family]
        while queue and sectors.get(queue[0].sector, 0) >= config.sector_cap:
            dropped = queue.pop(0)
            skipped.append((dropped.symbol, dropped.side, CandidateSkip.SECTOR_CAP))
        return queue[0] if queue else None

    while len(picked) < budget:
        active = [family for family in FAMILY_ORDER if head(family) is not None]
        if not active:
            break
        total = sum((config.family_weights[family] for family in active), _ZERO)
        if total == 0:
            break
        for family in active:
            deficits[family] += config.family_weights[family] / total
        for family in sorted(active, key=lambda f: (-deficits[f], FAMILY_ORDER.index(f))):
            while deficits[family] >= _ONE and len(picked) < budget and head(family) is not None:
                row = queues[family].pop(0)
                sectors[row.sector] = sectors.get(row.sector, 0) + 1
                picked.append(row)
                deficits[family] -= _ONE
    for family in FAMILY_ORDER:
        skipped.extend((row.symbol, row.side, CandidateSkip.QUOTA) for row in queues[family])
    return tuple(picked), deficits
