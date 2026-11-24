"""Sizing components of the risk engine: the Kelly cap of the evidence ladder, the size brakes,
the effective risk fraction, the stop sanity, the liquidation requirement, the leverage choice and
the two no-martingale rules (L0).

Owner document: master-prompt M§26 and M§44 (never raise risk after losses; size grows only on
    evidence), M§45 (sustainable compounding, leverage is not a size lever); RISK_PORTFOLIO.md
    RK-41 (every multiplier is at most 1), RK-44 (leverage is an output), RK-52 (the ladder),
    RK-54 and RK-55 (the no-martingale rules) and RK-72; GLOSSARY.md 0.5 (money is Decimal); the
    Phase 4 plan of 2026-10-15 (task R6, decisions D-04, D-07, D-08 and D-21; amendments 2, 6
    and 7).
Filled in: Phase 4 (AR-P-04), task R6.

What each part computes (the plan's words, then the decisions taken here; each only tightens or
is neutral):

* ``kelly_cap``, the evidence ladder (D-07) as one state machine per book and strategy version
  (D-08: buckets are pooled per book and strategy version). The expectancy form on the net R of
  the bucket's closed trades: ``mu_LB = mu - t x s / sqrt(n)`` with ``t`` the first-order
  Cornish-Fisher expansion of the Student quantile around the normal one, ``t = z + (z^3 + z) /
  (4 (n - 1))`` (``z = 1.2816`` at 90 %, ``KELLY_QUANTILES``), and ``f = kappa x max(0, mu_LB) /
  (s^2 + mu^2)``; ``f`` is the smaller of the value on the last ``risk.inv.kelly_recent_trades``
  trades and on all of them (the decay). BOOTSTRAP (fewer than ``risk.inv.kelly_n_min`` trades)
  gives the initial fraction, a new bucket at most the pooled cap of its book; NO_EDGE (``f`` = 0)
  the probe fraction outside LIVE and nothing in LIVE (``RISK.KELLY_NO_EDGE``); ACTIVE ``clamp(f,
  probe, per-trade cap)``. Every update clamps: the new cap is ``min(computed, old cap)``, except
  one step up of at most ``risk.inv.kelly_step_up_fraction`` when a full
  ``risk.inv.kelly_step_up_period_s`` has passed since the last step, the book is at a new closed-
  equity high and the last closed trade was not a loss. Decreases apply at once.
  Decisions: the mean and the variance are exact rationals; the one square root is taken in a
  50-digit Decimal context and moved one unit UP (so ``mu_LB`` is never overstated) and ``f`` is
  cut DOWN to ``RATIO_QUANTUM``; fewer than two trades have no lower bound (``f`` = 0). The stored
  cap of NO_EDGE is the probe fraction and the LIVE zero is applied when it is read
  (``kelly_fraction_for``), so a LIVE book that regains an edge climbs from the probe, one step a
  period, instead of staying at zero for ever. Every computed value is also kept within the
  per-trade cap the caller gives (the bootstrap and probe values too): plan amendment 6 lets the
  working layer pass a cap below its ceiling.
* The brakes (RK-41), each in [0, 1] and a pure function of its input: ``vol_multiplier =
  clamp(sigma_ref / sigma_now, floor, 1)``; ``drawdown_multiplier`` 1 up to
  ``risk.inv.brake.drawdown_start``, then linear down to ``risk.inv.brake.drawdown_floor`` at the
  drawdown limit; ``day_multiplier``, ``streak_multiplier``, ``resume_multiplier`` and
  ``session_multiplier`` (within ``risk.inv.brake.session_window_s`` of a TradFi session
  transition, D-17). A ratio is cut DOWN to ``RATIO_QUANTUM``. Decision: a TradFi moment that no
  segment of the schedule covers takes the session brake (the gate of task R10 refuses the entry
  anyway; the brake only lowers). Plan amendment 2's event multiplier and the later downward-only
  factors of D-08 (hand-off HA-04) are further members of the ``multipliers`` argument of
  ``effective_risk_fraction``; none of them has a producer in this task.
* ``effective_risk_fraction``: ``min(f_req, Kelly cap, per-trade cap) x the product of the brakes``,
  cut down to ``RATIO_QUANTUM``, then at most the re-entry cap of RK-54.
* ``stop_sanity``: ``RISK.STOP_TOO_TIGHT`` when ``d_stop < max(k_atr x ATR14 / P, k_cost x the
  round-trip cost)`` (``risk.inv.stop_min_atr_multiple``, ``risk.inv.stop_min_cost_multiple``), or
  when the stop is not beyond the recent swing level the plan gives (plan amendment 6: the stop is
  at least ``max(1.5 x ATR14, beyond the recent swing, 4 x round-trip cost)``; the ATR multiple's
  default is 1.5). Decision: a plan without a swing level skips that term only.
  Decision: the round-trip cost is the entry and the exit fee rates (a rebate counts as zero);
  the stop slippage is already in the loss per unit.
* ``liquidation_requirement = max((B + 1) x d_x, k_sigma x sigma_d, the minimum distance, the TradFi
  open move)`` as a fraction of the entry price, ``d_x`` the stop distance with the slipped stop.
  Plan amendments 6 and 7 place the liquidation "at least 3 x the stop distance BEYOND the stop",
  so the distance from the entry is ``(B + 1) x d_x`` with ``B = risk.limits.min_liq_buffer_ratio``
  (the R6 text wrote ``3 x d_x`` from the entry; the amendment is later and only tightens).
* ``choose_leverage`` (D-04): ``L_hi`` = the largest integer at most every cap (global, family,
  the bracket's maximum at the notional, the request) whose ISOLATED liquidation estimate meets the
  requirement, searched downward; ``L*`` = the smallest integer with ``N / L <= M_max x E -
  M_used`` and ``|N| x min(s, 1 / L) <= g_pos x E`` (CROSSED: ``|N| x s``, no leverage bounds it);
  when ``L* > L_hi`` the notional is clipped (``RISK.LIMIT_STRESS_LOSS`` or
  ``RISK.LIMIT_MARGIN_BUDGET``). Leverage never enlarges the notional the risk caps gave (RK-72).
  An ADD keeps at least the existing leverage (an isolated leverage cannot be lowered with a
  position open, Binance -4161). Decisions: the isolated wallet of the estimate is the initial
  margin at ``L`` cut DOWN to ``MONEY_QUANTUM`` (a smaller wallet puts the liquidation nearer, the
  safe side); a clipped quantity is checked again against the requirement at ``L_hi``.
* ``reentry_clip`` (RK-54, ``RISK.INV_LOSS_CHASING``): after a loss on the same instrument within
  ``risk.inv.martingale_window_s`` (and no later trade on it closed at R >= 0), quantity and risk
  fraction are at most the smallest of those losing trades'.
* ``add_on_loss_side`` (RK-55, ``RISK.INV_NO_MARTINGALE``): an ADD is refused when the mark lies on
  the loss side of the combined position's weighted entry. Decision (review A-math F2, M§26): also
  when the held position is losing (the mark on the loss side of its own entry) or the add's price
  lies on the loss side of the held entry, so a far LIMIT add cannot average down a losing trade.

Fail closed: a NaN, a negative fraction or a missing input raises ``ValueError`` (the engine's
caller turns it into ``RISK.CALC_FAILURE``); an unknown maintenance rate or ``cum`` rejects the
leverage choice with ``RISK.CALC_FAILURE``. Exact rationals throughout, no float, no I/O, no clock.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketTable,
    SessionSegment,
    TradeOutcome,
    session_at,
)
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST, RiskBook
from trader_domain.risk_limits import RiskLimitSet, RiskMethod
from trader_domain.risk_money import (
    MONEY_QUANTUM,
    LiquidationEstimate,
    LiquidationStatus,
    bracket_for,
    combined_entry,
    liquidation_price,
)
from trader_domain.risk_stats import RATIO_QUANTUM, AtrEstimate, VolQuality
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, MarginModel

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

KELLY_QUANTILES: Final = MappingProxyType({Decimal("0.90"): Decimal("1.2816")})
"""The one-sided normal quantile ``z`` of each Kelly confidence level the plan gives (0.90:
1.2816). Another level has no row and is refused (computing the quantile would need ``log``)."""
MS_PER_S: Final = 1000
_MIN_RESULTS: Final = 2
"""A sample standard deviation needs two results."""
_SQRT_CONTEXT: Final = Context(
    prec=50, rounding=ROUND_CEILING, traps=[InvalidOperation, DivisionByZero, Overflow]
)
"""Engineering bound, no document id: 50 digits for the one square root of the Kelly bound, the
division rounded up (``mu_LB`` is never overstated by it)."""
_EXACT: Final = Context(
    prec=400,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact],
)
"""The context of exact products of a whole count and a quantum (traps ``Inexact``)."""
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_SIGNS: Final = MappingProxyType({PositionDirection.LONG: 1, PositionDirection.SHORT: -1})
_BOOKS_WITH_PROBE: Final = frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER})
"""The books that keep learning at the probe fraction when the bucket has no edge (M§52)."""
_INVERSE_MODELS: Final = frozenset({MarginModel.BINANCE_COINM})
_VALUED_MODELS: Final = frozenset({MarginModel.OKX_SWAP})


# ---------------------------------------------------------------------------------------------
# Checks and exact conversions
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    return value


def _positive(value: object, what: str) -> Fraction:
    number = _decimal(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return Fraction(number)


def _not_negative(value: object, what: str) -> Fraction:
    number = _decimal(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return Fraction(number)


def _unit(value: object, what: str) -> Fraction:
    """A factor or a share in [0, 1]."""
    number = _not_negative(value, what)
    if number > 1:
        raise ValueError(f"{what} lies in [0, 1]")
    return number


def _integer(value: object, minimum: int, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{what} is an integer of at least {minimum}")
    return value


def _sign(side: object) -> int:
    if not isinstance(side, PositionDirection) or side not in _SIGNS:
        raise ValueError("a side is LONG or SHORT")
    return _SIGNS[side]


def _on_grid(value: Fraction, quantum: Decimal) -> Decimal:
    """``value`` cut DOWN to a whole number of ``quantum``, exactly."""
    count = math.floor(value / Fraction(quantum))
    return _EXACT.multiply(Decimal(count), quantum)


def _ratio_down(value: Fraction) -> Decimal:
    """A factor or a fraction cut DOWN to ``RATIO_QUANTUM`` (never larger than the exact one)."""
    return _on_grid(value, RATIO_QUANTUM)


def _exact(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (else ``Inexact``)."""
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


# ---------------------------------------------------------------------------------------------
# The Kelly cap (the evidence ladder, D-07)
# ---------------------------------------------------------------------------------------------


class KellyPhase(StrEnum):
    """Where a bucket stands on the evidence ladder (D-07, the M§44 evidence path)."""

    BOOTSTRAP = "BOOTSTRAP"
    """Fewer closed trades than ``risk.inv.kelly_n_min``: the initial fraction."""
    NO_EDGE = "NO_EDGE"
    """Enough trades and no positive lower bound of the edge: the probe fraction, 0 in LIVE."""
    ACTIVE = "ACTIVE"
    """A positive lower bound: the clamped Kelly fraction."""


@dataclass(frozen=True, slots=True, kw_only=True)
class KellyTerms:
    """The numbers of the ladder: the per-trade fractions of the limit set, the Kelly fraction
    ``kappa`` and the ``risk.inv.kelly_*`` constants. ``max_fraction`` is the per-trade cap in
    force (the user's ceiling, or a tighter working value, plan amendment 6)."""

    initial_fraction: Decimal
    probe_fraction: Decimal
    max_fraction: Decimal
    kelly_fraction: Decimal
    n_min: int
    quantile: Decimal
    step_up_fraction: Decimal
    step_up_period_s: int
    recent_trades: int

    def __post_init__(self) -> None:
        """Every share in (0, 1], kappa at most 0.5, the counts at least 1."""
        for name in ("initial_fraction", "probe_fraction", "max_fraction", "step_up_fraction"):
            share = _positive(getattr(self, name), name)
            if share > 1:
                raise ValueError(f"{name} lies in (0, 1]")
        kappa = _positive(self.kelly_fraction, "the Kelly fraction")
        if kappa > Fraction(1, 2):
            raise ValueError("the Kelly fraction lies in (0, 0.5]: full Kelly is forbidden")
        _positive(self.quantile, "the quantile")
        for name in ("n_min", "step_up_period_s", "recent_trades"):
            _integer(getattr(self, name), 1, name)


def kelly_terms(limits: RiskLimitSet, method: RiskMethod) -> KellyTerms:
    """The ladder's numbers from the user's limit set and the method constants.

    Raises:
        ValueError: ``risk.inv.kelly_confidence`` has no row in ``KELLY_QUANTILES``.
    """
    quantile = KELLY_QUANTILES.get(method.kelly_confidence)
    if quantile is None:
        raise ValueError("no normal quantile for this Kelly confidence level")
    return KellyTerms(
        initial_fraction=limits.initial_risk_fraction,
        probe_fraction=limits.probe_risk_fraction,
        max_fraction=limits.max_risk_per_trade_fraction,
        kelly_fraction=limits.kelly_fraction,
        n_min=method.kelly_n_min,
        quantile=quantile,
        step_up_fraction=method.kelly_step_up_fraction,
        step_up_period_s=method.kelly_step_up_period_s,
        recent_trades=method.kelly_recent_trades,
    )


def student_quantile(trades: int, quantile: Decimal) -> Fraction:
    """The one-sided Student quantile for ``trades`` closed trades (``trades - 1`` degrees of
    freedom), from the first-order Cornish-Fisher expansion around the normal quantile ``z``:
    ``z + (z^3 + z) / (4 (n - 1))``, exactly.

    Raises:
        ValueError: fewer than two trades, or a quantile that is not above zero.
    """
    count = _integer(trades, 2, "the number of trades")
    z = _positive(quantile, "the quantile")
    return z + (z**3 + z) / (4 * (count - 1))


def _upper_root(value: Fraction) -> Fraction:
    """A square root of ``value`` (>= 0) that is never below the exact one."""
    if value == 0:
        return _ZERO
    ratio = _SQRT_CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))
    return Fraction(_SQRT_CONTEXT.next_plus(_SQRT_CONTEXT.sqrt(ratio)))


def kelly_lcb_fraction(
    results: Sequence[Decimal], *, kelly_fraction: Decimal, quantile: Decimal
) -> Decimal:
    """The Kelly fraction on the lower confidence bound of the expectancy of ``results`` (net R
    of closed trades): ``kappa x max(0, mu_LB) / (s^2 + mu^2)`` with ``mu_LB = mu - t s /
    sqrt(n)``, ``s`` the sample standard deviation, cut DOWN to ``RATIO_QUANTUM``. Fewer than two
    results have no bound: 0.

    Raises:
        ValueError: a result that is not a finite Decimal, a Kelly fraction outside (0, 0.5] or a
            quantile that is not above zero.
    """
    kappa = _positive(kelly_fraction, "the Kelly fraction")
    if kappa > Fraction(1, 2):
        raise ValueError("the Kelly fraction lies in (0, 0.5]: full Kelly is forbidden")
    values = [Fraction(_decimal(value, "a trade result")) for value in results]
    _positive(quantile, "the quantile")
    count = len(values)
    if count < _MIN_RESULTS:
        return Decimal(0)
    mu = sum(values, _ZERO) / count
    var = sum(((value - mu) ** 2 for value in values), _ZERO) / (count - 1)
    t = student_quantile(count, quantile)
    lower = mu - t * _upper_root(var / count)
    if lower <= 0:
        return Decimal(0)
    return _ratio_down(kappa * lower / (var + mu * mu))


@dataclass(frozen=True, slots=True, kw_only=True)
class KellyState:
    """The ladder of one bucket (book and strategy version): its phase, the cap in force (a
    fraction of equity, never below the probe fraction), how many closed trades it has seen and
    when the cap last stepped up (or the bucket started). Task R8 keeps it in the risk state."""

    phase: KellyPhase
    cap: Decimal
    trades: int
    last_step_utc_ns: int

    def __post_init__(self) -> None:
        """The cap is a share in (0, 1]; the counts are not negative."""
        cap = _positive(self.cap, "the Kelly cap")
        if cap > 1:
            raise ValueError("the Kelly cap lies in (0, 1]")
        _integer(self.trades, 0, "the number of trades")
        _integer(self.last_step_utc_ns, 0, "the time of the last step")


def _bootstrap_value(terms: KellyTerms, pooled_cap: Decimal | None) -> Fraction:
    value = min(Fraction(terms.initial_fraction), Fraction(terms.max_fraction))
    if pooled_cap is not None:
        value = min(value, _positive(pooled_cap, "the pooled cap"))
    return value


def kelly_start(terms: KellyTerms, *, at_utc_ns: int, pooled_cap: Decimal | None) -> KellyState:
    """A new bucket: BOOTSTRAP at ``min(initial, per-trade cap, pooled cap)``. ``pooled_cap`` is
    the cap in force of the book's pooled bucket (all its strategy versions), None when the book
    has none yet; a new version never starts above its book's evidence.

    Raises:
        ValueError: a time that is not an integer of zero or more, a pooled cap not above zero.
    """
    return KellyState(
        phase=KellyPhase.BOOTSTRAP,
        cap=_exact(_bootstrap_value(terms, pooled_cap)),
        trades=0,
        last_step_utc_ns=_integer(at_utc_ns, 0, "the start time"),
    )


def _bucket(outcomes: Sequence[TradeOutcome]) -> list[Decimal]:
    """The net R of one bucket's trades, oldest first, after checking they form one bucket."""
    if any(not isinstance(outcome, TradeOutcome) for outcome in outcomes):
        raise ValueError("a Kelly bucket holds TradeOutcome records")
    buckets = {(outcome.book, outcome.strategy_version_id) for outcome in outcomes}
    if len(buckets) > 1:
        raise ValueError("a Kelly bucket holds the trades of one book and strategy version")
    closes = [outcome.closed_utc_ns for outcome in outcomes]
    if closes != sorted(closes):
        raise ValueError("a Kelly bucket lists its trades in the order they closed")
    return [outcome.r_net for outcome in outcomes]


def _computed(
    terms: KellyTerms, results: Sequence[Decimal], pooled_cap: Decimal | None
) -> tuple[KellyPhase, Fraction]:
    """The phase and the value of the ladder before the clamp."""
    ceiling = Fraction(terms.max_fraction)
    if len(results) < terms.n_min:
        return KellyPhase.BOOTSTRAP, _bootstrap_value(terms, pooled_cap)
    recent = results[-terms.recent_trades :]
    edge = min(
        Fraction(
            kelly_lcb_fraction(window, kelly_fraction=terms.kelly_fraction, quantile=terms.quantile)
        )
        for window in (results, recent)
    )
    probe = min(Fraction(terms.probe_fraction), ceiling)
    if edge <= 0:
        return KellyPhase.NO_EDGE, probe
    return KellyPhase.ACTIVE, min(max(edge, probe), ceiling)


def kelly_cap(
    state: KellyState,
    outcomes: Sequence[TradeOutcome],
    *,
    terms: KellyTerms,
    now_utc_ns: int,
    at_closed_equity_high: bool,
    pooled_cap: Decimal | None,
) -> KellyState:
    """The ladder after the bucket's closed trades ``outcomes`` (all of them, in close order).

    The computed value (phase BOOTSTRAP, NO_EDGE or ACTIVE, module docstring) replaces the cap
    when it is not larger (a decrease applies at once). A larger value is taken only as one step
    of at most ``step_up_fraction`` and only when all hold: a full ``step_up_period_s`` has passed
    since ``state.last_step_utc_ns``, ``at_closed_equity_high`` (the book is at a new closed-
    equity high) and the last closed trade was not a loss; the result never exceeds the per-trade
    cap. Otherwise the cap stays (the clamp ``min(computed, old)``).

    Raises:
        ValueError: trades of more than one bucket or out of close order, fewer trades than the
            state has already seen, a time before the last step, or an input out of range.
    """
    results = _bucket(outcomes)
    if len(results) < state.trades:
        raise ValueError("a bucket never loses closed trades")
    now = _integer(now_utc_ns, state.last_step_utc_ns, "the update time")
    phase, computed = _computed(terms, results, pooled_cap)
    old = Fraction(state.cap)
    cap, stepped = old, state.last_step_utc_ns
    if computed <= old:
        cap = computed
    elif (
        now - state.last_step_utc_ns >= terms.step_up_period_s * NS_PER_S
        and at_closed_equity_high is True
        and bool(outcomes)
        and not outcomes[-1].is_loss
    ):
        step = old * (1 + Fraction(terms.step_up_fraction))
        cap = min(computed, step, Fraction(terms.max_fraction))
        stepped = now
    return KellyState(
        phase=phase, cap=_on_grid(cap, RATIO_QUANTUM), trades=len(results), last_step_utc_ns=stepped
    )


def kelly_fraction_for(state: KellyState, book: RiskBook) -> tuple[Decimal, RiskCode | None]:
    """The fraction the ladder allows in ``book`` and its code: NO_EDGE gives the probe cap with
    ``RISK.KELLY_NO_EDGE`` (information) in BACKTEST, SIMULATION and PAPER, and zero with
    ``RISK.KELLY_NO_EDGE`` (a refusal) in LIVE; BOOTSTRAP and ACTIVE give the cap and no code."""
    if state.phase is KellyPhase.NO_EDGE:
        if book in _BOOKS_WITH_PROBE:
            return state.cap, RiskCode.KELLY_NO_EDGE
        return Decimal(0), RiskCode.KELLY_NO_EDGE
    return state.cap, None


# ---------------------------------------------------------------------------------------------
# The brakes (multipliers in [0, 1])
# ---------------------------------------------------------------------------------------------


def vol_multiplier(*, sigma_ref: Decimal, sigma_now: Decimal, floor: Decimal) -> Decimal:
    """``clamp(sigma_ref / sigma_now, floor, 1)``, cut down to ``RATIO_QUANTUM`` (``floor`` is
    ``risk.limits.vol_multiplier_floor``).

    Raises:
        ValueError: a sigma not above zero or a floor outside (0, 1].
    """
    reference = _positive(sigma_ref, "sigma_ref")
    current = _positive(sigma_now, "sigma_now")
    lowest = _positive(floor, "the volatility floor")
    if lowest > 1:
        raise ValueError("the volatility floor lies in (0, 1]")
    ratio = min(reference / current, _ONE)
    return max(_ratio_down(ratio), _exact(lowest))


def drawdown_multiplier(*, drawdown: Decimal, limit: Decimal, method: RiskMethod) -> Decimal:
    """1 while ``drawdown`` is at most ``risk.inv.brake.drawdown_start``, then linear down to
    ``risk.inv.brake.drawdown_floor`` at the drawdown ``limit`` (the floor at and beyond it, and
    beyond the start when the limit is not above it), cut down to ``RATIO_QUANTUM``.

    Raises:
        ValueError: a negative drawdown or a limit not above zero.
    """
    depth = _not_negative(drawdown, "the drawdown")
    end = _positive(limit, "the drawdown limit")
    start = Fraction(method.brake_drawdown_start)
    floor = Fraction(method.brake_drawdown_floor)
    if depth <= start:
        return Decimal(1)
    if end <= start or depth >= end:
        return _exact(floor)
    return _ratio_down(_ONE - (_ONE - floor) * (depth - start) / (end - start))


def day_multiplier(*, day_loss: Decimal, daily_limit: Decimal, method: RiskMethod) -> Decimal:
    """``risk.inv.brake.day_multiplier`` once the day's loss (a fraction of the day-start equity,
    above zero for a loss) reaches ``risk.inv.brake.day_trigger_share`` of the daily limit, else 1.

    Raises:
        ValueError: a day loss that is not a finite Decimal, a limit not above zero.
    """
    loss = Fraction(_decimal(day_loss, "the day loss"))
    limit = _positive(daily_limit, "the daily limit")
    if loss >= Fraction(method.brake_day_trigger_share) * limit:
        return method.brake_day_multiplier
    return Decimal(1)


def streak_multiplier(*, consecutive_losses: int, method: RiskMethod) -> Decimal:
    """``risk.inv.brake.streak_multiplier`` after ``risk.inv.brake.streak_losses`` losses in a row,
    else 1.

    Raises:
        ValueError: a count that is not an integer of zero or more.
    """
    count = _integer(consecutive_losses, 0, "the loss streak")
    if count >= method.brake_streak_losses:
        return method.brake_streak_multiplier
    return Decimal(1)


def resume_multiplier(*, closed_since_release: int | None, method: RiskMethod) -> Decimal:
    """``risk.inv.brake.resume_multiplier`` for the first ``risk.inv.brake.resume_trades`` closed
    trades after a latch release or a resume (D-06), else 1; None means no release ever happened.

    Raises:
        ValueError: a count that is not an integer of zero or more.
    """
    if closed_since_release is None:
        return Decimal(1)
    count = _integer(closed_since_release, 0, "the trades since the release")
    if count < method.brake_resume_trades:
        return method.brake_resume_multiplier
    return Decimal(1)


def _transitions(segments: Sequence[SessionSegment]) -> list[int]:
    """The boundaries where the session type changes (an edge of the known schedule counts)."""
    boundaries = sorted({s.start_ms for s in segments} | {s.end_ms for s in segments})
    found: list[int] = []
    for moment in boundaries:
        before = {s.session_type for s in segments if s.end_ms == moment}
        after = {s.session_type for s in segments if s.start_ms == moment}
        if before != after:
            found.append(moment)
    return found


def session_multiplier(
    *,
    family: ContractFamily,
    segments: Sequence[SessionSegment],
    now_ms: int,
    method: RiskMethod,
) -> Decimal:
    """``risk.inv.brake.session_multiplier`` for a TradFi contract within
    ``risk.inv.brake.session_window_s`` of a session transition of its schedule (before or after
    it, the edge included) or at a moment no segment covers; 1 otherwise and for every other
    family (D-17).

    Raises:
        ValueError: the UNKNOWN family, a time that is not an integer of zero or more.
    """
    if not family.is_known:
        raise ValueError("a session brake needs a known family")
    now = _integer(now_ms, 0, "the time")
    if family is not ContractFamily.TRADIFI_PERPETUAL:
        return Decimal(1)
    window = method.brake_session_window_s * MS_PER_S
    near = any(abs(now - moment) <= window for moment in _transitions(segments))
    if near or session_at(segments, now) is None:
        return method.brake_session_multiplier
    return Decimal(1)


# ---------------------------------------------------------------------------------------------
# The effective risk fraction
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectiveRisk:
    """``f_eff`` and the term that bound it: ``RISK.LIMIT_RISK_PER_TRADE`` (the per-trade cap or
    the Kelly cap below the request), ``RISK.KELLY_NO_EDGE`` (a Kelly cap of zero),
    ``RISK.INV_LOSS_CHASING`` (the re-entry cap of RK-54), or None (the request, at most braked).
    ``brake`` is the product of the multipliers."""

    fraction: Decimal
    binding: RiskCode | None
    brake: Decimal


def effective_risk_fraction(
    *,
    requested: Decimal,
    kelly_cap: Decimal,
    per_trade_cap: Decimal,
    multipliers: Sequence[Decimal],
    reentry_cap: Decimal | None,
) -> EffectiveRisk:
    """``min(requested, kelly_cap, per_trade_cap) x the product of multipliers``, cut down to
    ``RATIO_QUANTUM``, then at most ``reentry_cap`` (RK-54). Every multiplier lies in [0, 1], so
    nothing here makes a size larger than the smallest of its caps (RK-41).

    Raises:
        ValueError: a fraction outside [0, 1] or a multiplier outside [0, 1].
    """
    request = _unit(requested, "the requested fraction")
    kelly = _unit(kelly_cap, "the Kelly cap")
    ceiling = _unit(per_trade_cap, "the per-trade cap")
    brake = _ONE
    for factor in multipliers:
        brake *= _unit(factor, "a multiplier")
    base = min(request, kelly, ceiling)
    binding: RiskCode | None = None
    if kelly == 0:
        binding = RiskCode.KELLY_NO_EDGE
    elif base < request:
        binding = RiskCode.LIMIT_RISK_PER_TRADE
    fraction = _ratio_down(base * brake)
    if reentry_cap is not None:
        clip = _unit(reentry_cap, "the re-entry cap")
        if clip < Fraction(fraction):
            fraction = _exact(clip)
            binding = RiskCode.INV_LOSS_CHASING
    return EffectiveRisk(fraction=fraction, binding=binding, brake=_ratio_down(brake))


def notional_to_risk_fraction(
    notional_fraction: Decimal, *, loss_per_unit: Decimal, unit_notional: Decimal
) -> Decimal:
    """The risk fraction a NOTIONAL_FRACTION request implies: ``v x L_u / unit notional``, the
    notional of one unit being the entry price (linear) or the contract size (inverse), cut down
    to ``RATIO_QUANTUM`` so the converted request never exceeds the notional asked for.

    Raises:
        ValueError: a notional fraction that is negative, a loss per unit or a unit notional that
            is not above zero.
    """
    value = _not_negative(notional_fraction, "the notional fraction")
    loss = _positive(loss_per_unit, "the loss per unit")
    unit = _positive(unit_notional, "the unit notional")
    return _ratio_down(value * loss / unit)


# ---------------------------------------------------------------------------------------------
# The stop sanity and the liquidation requirement
# ---------------------------------------------------------------------------------------------


def stop_distance_fraction(
    *,
    side: PositionDirection,
    entry_price: Decimal,
    stop_price: Decimal,
    stop_slippage: Decimal,
    slippage_k: Decimal,
) -> Decimal:
    """``d_x = |P_e - S_x| / P_e``, ``S_x`` the stop moved by ``k_s x stop_slippage`` to the loss
    side (as in ``risk_money.loss_per_unit``), rounded UP to ``RATIO_QUANTUM`` (a larger distance
    is a larger requirement).

    Raises:
        ValueError: a FLAT side, a price not above zero, a stop not on the loss side, a negative
            slippage or multiplier, or a slipped stop at or below zero.
    """
    sign = _sign(side)
    entry = _positive(entry_price, "the entry price")
    stop = _positive(stop_price, "the stop price")
    moved = _not_negative(stop_slippage, "the stop slippage") * _not_negative(
        slippage_k, "the slippage multiplier"
    )
    if sign * (entry - stop) <= 0:
        raise ValueError("the stop lies on the loss side of the entry")
    slipped = stop - sign * moved
    if slipped <= 0:
        raise ValueError("the slipped stop is not a price above zero")
    distance = abs(entry - slipped) / entry
    count = math.ceil(distance / Fraction(RATIO_QUANTUM))
    return _EXACT.multiply(Decimal(count), RATIO_QUANTUM)


def round_trip_cost_fraction(*, entry_fee_rate: Decimal, exit_fee_rate: Decimal) -> Decimal:
    """The round-trip cost as a fraction of price: the entry and exit fee rates, a rebate (a
    negative rate) counted as zero.

    Raises:
        ValueError: a rate that is not a finite Decimal in (-1, 1).
    """
    rates = [Fraction(_decimal(rate, "a fee rate")) for rate in (entry_fee_rate, exit_fee_rate)]
    if not all(-1 < rate < 1 for rate in rates):
        raise ValueError("a fee rate lies in (-1, 1)")
    return _exact(sum((max(_ZERO, rate) for rate in rates), _ZERO))


def stop_sanity(
    *,
    entry_price: Decimal,
    stop_price: Decimal,
    swing_price: Decimal | None,
    atr: AtrEstimate,
    round_trip_cost: Decimal,
    method: RiskMethod,
) -> RiskCode | None:
    """``RISK.STOP_TOO_TIGHT`` when the stop distance ``|P_e - S| / P_e`` is below ``max(k_atr x
    ATR14 / P_e, k_cost x round_trip_cost)``, or when the stop does not lie beyond the recent
    swing (plan amendment 6): a long's stop at or above ``swing_price`` (the swing low), a short's
    at or below it (the swing high). ``swing_price`` None means the plan gave no swing level: that
    term is skipped (the ATR and cost terms still apply). ``RISK.STATS_UNAVAILABLE`` when the ATR
    is not OK; None when the stop is sane. The side is the stop's: below the entry is a long.

    Raises:
        ValueError: a price not above zero, the stop at the entry, a negative cost.
    """
    entry = _positive(entry_price, "the entry price")
    stop = _positive(stop_price, "the stop price")
    cost = _not_negative(round_trip_cost, "the round-trip cost")
    if stop == entry:
        raise ValueError("a stop lies away from the entry")
    if swing_price is not None:
        swing = _positive(swing_price, "the swing price")
        long_side = stop < entry
        if (long_side and stop >= swing) or (not long_side and stop <= swing):
            return RiskCode.STOP_TOO_TIGHT
    if atr.quality is not VolQuality.OK or atr.atr is None:
        return RiskCode.STATS_UNAVAILABLE
    noise = Fraction(method.stop_min_atr_multiple) * _not_negative(atr.atr, "the ATR") / entry
    costs = Fraction(method.stop_min_cost_multiple) * cost
    if abs(entry - stop) / entry < max(noise, costs):
        return RiskCode.STOP_TOO_TIGHT
    return None


def liquidation_requirement(
    *,
    stop_distance: Decimal,
    sigma_d: Decimal,
    limits: RiskLimitSet,
    open_move: Decimal | None,
) -> Decimal:
    """The least distance from the entry to the liquidation price, as a fraction of the entry:
    ``max((B + 1) x d_x, k_sigma x sigma_d, the minimum distance, the TradFi open move)`` with
    ``B = risk.limits.min_liq_buffer_ratio`` (the liquidation lies B stop distances BEYOND the
    stop, plan amendments 6 and 7), ``k_sigma = risk.limits.min_liq_sigma_multiple`` and the
    minimum ``risk.limits.min_liq_distance_fraction``. ``open_move`` is the move a TradFi
    contract may gap at the session reopen (None for every other family). A stop distance of zero
    is an ADD whose declared stop locks a profit at or beyond the combined entry: its first term
    asks for nothing and the other terms decide.

    Raises:
        ValueError: a negative distance, a sigma not above zero, a negative open move.
    """
    distance = _not_negative(stop_distance, "the stop distance")
    sigma = _positive(sigma_d, "sigma_d")
    terms = [
        (Fraction(limits.min_liq_buffer_ratio) + 1) * distance,
        Fraction(limits.min_liq_sigma_multiple) * sigma,
        Fraction(limits.min_liq_distance_fraction),
    ]
    if open_move is not None:
        terms.append(_not_negative(open_move, "the open move"))
    return _exact(max(terms))


# ---------------------------------------------------------------------------------------------
# The leverage choice (D-04)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class LeverageCase:
    """Everything the leverage choice of one candidate reads.

    The position: ``side``, ``quantity`` in the segment's unit (base coin, or contracts on COIN-M
    and OKX), the planned ``entry_price``, the quantity ``step`` and the price ``tick``; for an ADD
    the COMBINED position. The contract: its margin ``model`` and bracket ``table``,
    ``contract_size`` (BINANCE_COINM only), ``contract_value`` (OKX_SWAP only) and ``venue_terms``
    (BYBIT_LINEAR and OKX_SWAP only). The caps: ``leverage_caps`` (the global and family caps and
    the request, when there is one), ``requirement`` (``liquidation_requirement``),
    ``stress_move`` (s), ``margin_type``. The account: ``equity`` (E of the venue that pays),
    ``margin_cap_fraction`` (``M_max``), ``margin_used`` (the margin already posted in the pool,
    without this position's own), ``stress_cap_fraction`` (``g_pos``) and ``existing_leverage``
    (the leverage of the held position an ADD joins, None for an entry).
    """

    side: PositionDirection
    model: MarginModel
    table: BracketTable
    quantity: Decimal
    entry_price: Decimal
    step: Decimal
    tick: Decimal
    contract_size: Decimal | None
    contract_value: Decimal | None
    venue_terms: VenueMarginTerms | None
    leverage_caps: tuple[int, ...]
    requirement: Decimal
    stress_move: Decimal
    margin_type: MarginType
    equity: Decimal
    margin_cap_fraction: Decimal
    margin_used: Decimal
    stress_cap_fraction: Decimal
    existing_leverage: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LeverageChoice:
    """The answer of ``choose_leverage``.

    ``leverage`` is the chosen integer (None when refused); ``quantity`` and ``notional`` the size
    at it (the case's own unless clipped, zero when refused); ``binding`` the code that clipped or
    refused (None when the case's size stands); ``lowest_feasible`` is L* and ``highest_allowed``
    L_hi (None when no leverage meets the requirement); ``liquidation`` the estimate at the chosen
    leverage and ``liq_distance`` its distance from the entry as a fraction (None for a position
    that is never liquidated).
    """

    leverage: int | None
    quantity: Decimal
    notional: Decimal
    binding: RiskCode | None
    lowest_feasible: int | None
    highest_allowed: int | None
    liquidation: LiquidationEstimate | None
    liq_distance: Decimal | None


def _contract_terms(case: LeverageCase) -> tuple[Fraction | None, Fraction]:
    """The contract size (inverse only) and the coin of one quantity unit (linear)."""
    inverse = case.model in _INVERSE_MODELS
    valued = case.model in _VALUED_MODELS
    if (case.contract_size is not None) != inverse:
        raise ValueError(f"{case.model} {'needs' if inverse else 'has no'} contract size")
    if (case.contract_value is not None) != valued:
        raise ValueError(f"{case.model} {'needs' if valued else 'has no'} contract value")
    size = None if case.contract_size is None else _positive(case.contract_size, "contract size")
    scale = (
        _ONE if case.contract_value is None else _positive(case.contract_value, "contract value")
    )
    return size, scale


def _notional(
    quantity: Fraction, price: Fraction, cs: Fraction | None, scale: Fraction
) -> Fraction:
    """The USD notional: ``q x scale x P`` (linear) or ``N x CS`` (inverse)."""
    return quantity * scale * price if cs is None else quantity * cs


def _bracket_size(
    case: LeverageCase, quantity: Fraction, cs: Fraction | None, scale: Fraction
) -> Fraction:
    """The size of the position at its entry in the unit of the table's basis."""
    price = Fraction(case.entry_price)
    if case.table.basis is BracketBasis.NOTIONAL:
        return _notional(quantity, price, cs, scale)
    return quantity if cs is None else quantity * cs / price


def _wallet(
    quantity: Fraction, price: Fraction, cs: Fraction | None, scale: Fraction, lever: int
) -> Decimal:
    """The isolated wallet at ``lever``: the initial margin in the margin asset, cut down."""
    margin = quantity * scale * price if cs is None else quantity * cs / price
    return _on_grid(margin / lever, MONEY_QUANTUM)


def _estimate(
    case: LeverageCase, quantity: Decimal, cs: Fraction | None, scale: Fraction, lever: int
) -> LiquidationEstimate:
    exact = Fraction(quantity)
    price = Fraction(case.entry_price)
    return liquidation_price(
        case.table,
        model=case.model,
        side=case.side,
        quantity=quantity,
        entry_price=case.entry_price,
        wallet=_wallet(exact, price, cs, scale, lever),
        contract_size=case.contract_size,
        contract_value=case.contract_value,
        tick=case.tick,
        cross=None,
        venue_terms=case.venue_terms,
    )


def _distance(case: LeverageCase, estimate: LiquidationEstimate) -> Fraction | None:
    """The estimate's distance from the entry as a fraction (None: never liquidated)."""
    if estimate.price is None:
        return None
    entry = Fraction(case.entry_price)
    return _SIGNS[case.side] * (entry - Fraction(estimate.price)) / entry


def _meets(case: LeverageCase, estimate: LiquidationEstimate) -> bool:
    """True when the estimate lies at least the requirement away from the entry."""
    if estimate.status is LiquidationStatus.NONE:
        return True
    if estimate.status is not LiquidationStatus.PRICE:
        return False
    distance = _distance(case, estimate)
    return distance is not None and distance >= Fraction(case.requirement)


def _refused(code: RiskCode, lowest: int | None, highest: int | None) -> LeverageChoice:
    return LeverageChoice(
        leverage=None,
        quantity=Decimal(0),
        notional=Decimal(0),
        binding=code,
        lowest_feasible=lowest,
        highest_allowed=highest,
        liquidation=None,
        liq_distance=None,
    )


def _caps(case: LeverageCase) -> list[int]:
    if not case.leverage_caps:
        raise ValueError("a leverage choice needs at least one cap")
    return [_integer(cap, 1, "a leverage cap") for cap in case.leverage_caps]


def _lowest_feasible(case: LeverageCase, notional: Fraction) -> int | None:
    """L*: the smallest integer with ``N / L <= budget`` and the stress share within
    ``g_pos x E`` (None: no leverage can, the budget is spent or a CROSSED stress is too large)."""
    equity = _positive(case.equity, "the equity")
    budget = _unit(case.margin_cap_fraction, "the margin cap") * equity - _not_negative(
        case.margin_used, "the margin used"
    )
    if budget <= 0:
        return None
    stress_room = _unit(case.stress_cap_fraction, "the stress cap") * equity
    move = _not_negative(case.stress_move, "the stress move")
    lowest = max(1, math.ceil(notional / budget))
    if notional * move > stress_room:
        if case.margin_type is not MarginType.ISOLATED or stress_room <= 0:
            return None
        # |N| x min(s, 1 / L) <= g E holds once 1 / L <= g E / |N|
        lowest = max(lowest, math.ceil(notional / stress_room))
    return lowest


def _clip_target(case: LeverageCase, lever: int) -> tuple[Fraction, RiskCode]:
    """The largest notional at ``lever`` within the margin budget and the stress share, and the
    code of the tighter of the two (the stress share on a tie, D-04)."""
    equity = Fraction(case.equity)
    budget = max(_ZERO, Fraction(case.margin_cap_fraction) * equity - Fraction(case.margin_used))
    margin_room = budget * lever
    move = Fraction(case.stress_move)
    share = min(move, Fraction(1, lever)) if case.margin_type is MarginType.ISOLATED else move
    if share == 0:
        return margin_room, RiskCode.LIMIT_MARGIN_BUDGET
    stress_cap = Fraction(case.stress_cap_fraction) * equity / share
    if stress_cap <= margin_room:
        return stress_cap, RiskCode.LIMIT_STRESS_LOSS
    return margin_room, RiskCode.LIMIT_MARGIN_BUDGET


def _highest_allowed(
    case: LeverageCase, quantity: Decimal, cs: Fraction | None, scale: Fraction, top: int
) -> tuple[int | None, bool]:
    """L_hi, searched downward from ``top``, and whether an estimate failed (CALC_FAILURE)."""
    for lever in range(top, 0, -1):
        estimate = _estimate(case, quantity, cs, scale, lever)
        if estimate.status is LiquidationStatus.CALC_FAILURE:
            return None, True
        if _meets(case, estimate):
            return lever, False
    return None, False


def choose_leverage(case: LeverageCase) -> LeverageChoice:
    """The leverage of a candidate under ISOLATED margin (D-04, module docstring).

    The notional N comes first, from the risk caps; leverage is chosen after and never makes N
    larger. ``L_hi`` is the largest integer at most every cap and the bracket's maximum at N whose
    isolated liquidation estimate lies at least ``requirement`` from the entry; ``L*`` the smallest
    integer that fits the margin budget and the stress share (and, for an ADD, at least the held
    position's leverage). ``L* <= L_hi`` gives ``L*`` and the case's size; ``L* > L_hi`` gives
    ``L_hi`` and the size clipped (down to the step) to what ``L_hi`` allows. Refusals:
    ``RISK.CALC_FAILURE`` (no tier at N, an unknown maintenance rate or ``cum``),
    ``RISK.LIMIT_LIQUIDATION_BUFFER`` (no leverage meets the requirement, or an ADD's held
    leverage is above ``L_hi``), the clip's code when nothing is left of the size. Under CROSSED
    the estimate is the isolated-equivalent one (task R9 also takes the full cross estimate and
    keeps the nearer) and the stress share is ``|N| x s`` whatever the leverage.

    Raises:
        ValueError: a case with a value out of range or a contract term its model does not take.
    """
    _sign(case.side)
    cs, scale = _contract_terms(case)
    quantity = _positive(case.quantity, "the quantity")
    price = _positive(case.entry_price, "the entry price")
    _positive(case.step, "the step")
    _positive(case.requirement, "the requirement")
    if case.margin_type not in {MarginType.ISOLATED, MarginType.CROSSED}:
        raise ValueError("a margin type is ISOLATED or CROSSED")
    caps = _caps(case)
    held = None
    if case.existing_leverage is not None:
        held = _integer(case.existing_leverage, 1, "the held leverage")
    notional = _notional(quantity, price, cs, scale)
    lowest = _lowest_feasible(case, notional)
    if lowest is not None and held is not None:
        lowest = max(lowest, held)
    highest, refusal = _search(case, quantity, cs, scale, caps, held)
    if refusal is not None or highest is None:
        return _refused(refusal or RiskCode.LIMIT_LIQUIDATION_BUFFER, lowest, highest)
    if lowest is not None and lowest <= highest:
        return _settle(case, lowest, case.quantity, None, lowest, highest)
    target, code = _clip_target(case, highest)
    unit = scale * price if cs is None else cs
    sized = _on_grid(min(quantity, target / unit), case.step)
    if sized <= 0:
        return _refused(code, lowest, highest)
    return _settle(case, highest, sized, code, lowest, highest)


def _search(
    case: LeverageCase,
    quantity: Fraction,
    cs: Fraction | None,
    scale: Fraction,
    caps: list[int],
    held: int | None,
) -> tuple[int | None, RiskCode | None]:
    """L_hi and the refusal, if any: CALC_FAILURE (no tier at N, an estimate that failed) or
    LIMIT_LIQUIDATION_BUFFER (no leverage meets the requirement, or the held one is above L_hi)."""
    tier = bracket_for(case.table, _exact_or_up(_bracket_size(case, quantity, cs, scale)))
    if tier is None:
        return None, RiskCode.CALC_FAILURE
    top = min([*caps, tier.max_leverage, MAX_LEVERAGE_REQUEST])
    highest, failed = _highest_allowed(case, case.quantity, cs, scale, top)
    if failed:
        return None, RiskCode.CALC_FAILURE
    if highest is None or (held is not None and held > highest):
        return highest, RiskCode.LIMIT_LIQUIDATION_BUFFER
    return highest, None


def _settle(
    case: LeverageCase,
    lever: int,
    quantity: Decimal,
    code: RiskCode | None,
    lowest: int | None,
    highest: int,
) -> LeverageChoice:
    """The answer at ``lever`` and ``quantity``, after checking the estimate there meets the
    requirement (else LIMIT_LIQUIDATION_BUFFER)."""
    cs, scale = _contract_terms(case)
    estimate = _estimate(case, quantity, cs, scale, lever)
    if not _meets(case, estimate):
        return _refused(RiskCode.LIMIT_LIQUIDATION_BUFFER, lowest, highest)
    notional = _notional(Fraction(quantity), Fraction(case.entry_price), cs, scale)
    distance = _distance(case, estimate)
    return LeverageChoice(
        leverage=lever,
        quantity=quantity,
        notional=_exact_or_up(notional),
        binding=code,
        lowest_feasible=lowest,
        highest_allowed=highest,
        liquidation=estimate,
        liq_distance=None if distance is None else _ratio_down(distance),
    )


def _exact_or_up(value: Fraction) -> Decimal:
    """A bracket size as a Decimal: exact when it has a finite decimal, else rounded UP at the
    8th decimal of the size unit (a larger size never lands in a laxer tier)."""
    try:
        return _exact(value)
    except Inexact:
        count = math.ceil(value / Fraction(MONEY_QUANTUM))
        return _EXACT.multiply(Decimal(count), MONEY_QUANTUM)


# ---------------------------------------------------------------------------------------------
# The no-martingale rules (RK-54, RK-55)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ReentryCap:
    """The RK-54 clip of a re-entry: at most ``quantity`` and ``risk_fraction`` (the smallest of
    the losing trades in the window), ``trade_ref`` the most recent of them."""

    quantity: Decimal
    risk_fraction: Decimal
    trade_ref: str


def reentry_clip(
    outcomes: Sequence[TradeOutcome],
    *,
    key: InstrumentKey,
    now_utc_ns: int,
    method: RiskMethod,
) -> ReentryCap | None:
    """The RK-54 clip (``RISK.INV_LOSS_CHASING``) of an entry on ``key``: the trades on that
    instrument that closed at a loss less than ``risk.inv.martingale_window_s`` before
    ``now_utc_ns`` and after its last trade that closed at R >= 0. None when there is none.

    Raises:
        ValueError: a record that is not a TradeOutcome or a time that is not an integer.
    """
    now = _integer(now_utc_ns, 0, "the time")
    if any(not isinstance(outcome, TradeOutcome) for outcome in outcomes):
        raise ValueError("a re-entry clip reads TradeOutcome records")
    window = method.martingale_window_s * NS_PER_S
    own = sorted(
        (outcome for outcome in outcomes if outcome.key == key),
        key=lambda outcome: outcome.closed_utc_ns,
    )
    losses: list[TradeOutcome] = []
    for outcome in own:
        if not outcome.is_loss:
            losses = []
        elif now - outcome.closed_utc_ns < window:
            losses.append(outcome)
    if not losses:
        return None
    return ReentryCap(
        quantity=min(outcome.quantity for outcome in losses),
        risk_fraction=min(outcome.risk_fraction for outcome in losses),
        trade_ref=losses[-1].trade_ref,
    )


def add_on_loss_side(
    *,
    side: PositionDirection,
    mark_price: Decimal,
    legs: Sequence[tuple[Decimal, Decimal]],
    contract_size: Decimal | None,
) -> bool:
    """True when an ADD would average down (RK-55, ``RISK.INV_NO_MARTINGALE``; M§26 never raise
    risk after losses). ``legs`` are (quantity, price): the held position's legs first and the add
    last. Refused when any holds (the tighter reading wins):

    * the mark lies on the loss side of the weighted entry of the combined position (RK-55's
      words): below it for a long, above it for a short;
    * the held position itself is losing: the mark on the loss side of the held legs' entry (an
      add far below the mark can pull the combined entry under the mark of a losing long);
    * the add's price lies on the loss side of the held entry (a long buying below it, a short
      selling above it).

    A price exactly at an entry is not on its loss side. Every entry is
    ``risk_money.combined_entry`` (harmonic for an inverse contract, rounded against the
    position).

    Raises:
        ValueError: a FLAT side, a mark not above zero, fewer than two legs, or as
            ``combined_entry``.
    """
    sign = _sign(side)
    mark = _positive(mark_price, "the mark price")
    if len(legs) < _MIN_RESULTS:
        raise ValueError("an ADD has the held legs and the add")
    combined = Fraction(combined_entry(legs, side=side, contract_size=contract_size))
    held = Fraction(combined_entry(legs[:-1], side=side, contract_size=contract_size))
    add_price = _positive(legs[-1][1], "the add price")
    return sign * (mark - combined) < 0 or sign * (mark - held) < 0 or sign * (add_price - held) < 0
