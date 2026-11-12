"""BT21e: the pure L0 PaperGate kernel: the PAPER-forward evidence status of ONE lineage.

One ``PaperEvidence`` of the PAPER book (``paper_evidence.build_episodes``), the ref of one of its
lineages, one frozen record of the other MEASURED inputs of that same lineage and one frozen record
of thresholds go in; an ordered tuple of per-item results (PASS, FAIL or UNKNOWN, each with a
reason), one overall verdict and the THROTTLE flag come out. The pattern is the one of
``paper_readiness`` and ``phase13_exit``, reusing ``paper_readiness.ReadinessStatus``. The overall
verdict is PASS only when EVERY item is PASS: an input that was not measured (``None``) makes its
item UNKNOWN and UNKNOWN never passes.

What the gate is (P12 AMENDMENT 1, .cache/p12-design/PLAN.md lines 1528-1529, and the learning
plan line 1746, "LIVE FROM THE FIRST DAY"): paper runs IN PARALLEL with live as learning and
comparison data. The PaperGate is DATA: the PAPER-forward comparison status that LE13 consumes,
plus the THROTTLE action of the BACKTEST consistency check. It is NEVER a lock in front of GO LIVE
or of LIVE probation, and nothing here unlocks, admits or refuses an entry.

The items, in their fixed order (plan section 4.5 PAPER forward, lines 559-566; learning plan 5.9):

* TRADES: ``LineageEvidence.trade_count >= min_trades`` (HYPOTHETICAL shadow rows are never in it).
* N_EFF: the input ``n_eff >= min_n_eff``.
* PAPER_DAYS: ``LineageEvidence.paper_days >= min_days``, whole days on the exchange clock only.
* REGIMES: the input count of distinct regime buckets ``>= min_regimes``.
* E_PROCESS: the input ``e_value`` of the absolute e-process on clipped net R at 2x stress. With
  ``elond`` false the test is ``e_value * alpha >= 1``, computed exactly. With ``elond`` true the
  e-LOND threshold ``1/alpha_j`` is an INPUT (LE1 ``ELondBudget``) and the test is also
  ``e_value >= threshold``. A threshold is refused unless ``threshold * alpha >= 2`` exactly: with
  ``gamma_j = 1/(j(j+1))`` and ``D_(j-1) + 1 <= j``, every ``alpha_j <= alpha/2``, so every e-LOND
  threshold is at least ``2/alpha`` (C14 thresholds 40, 120, 240, 400 at alpha 0.05). A
  threshold given while ``elond`` is false is refused too, never silently ignored. An e-value
  above the magnitude bound meets both tests (see "Input Decimals" below); a missing threshold
  under ``elond`` stays NOT_MEASURED even then.
* CHAMPION: no champion (``champion_ref`` None) makes the item NOT_REQUIRED. With a champion,
  ``vetoes_hold`` must be true and ``paired_lcb_r`` strictly above 0.
* SLIPPAGE: ``paper_slippage_bps <= slip_ratio_max * model_slippage_bps``, computed exactly.
* PROTECTION_INCIDENTS: zero.
* BACKTEST_CONSISTENCY: a ``live_ladder.ConsistencyResult``. CONSISTENT is PASS;
  BACKTEST_INCONSISTENT is FAIL and sets ``throttle`` (the producer's THROTTLE action); UNKNOWN
  is UNKNOWN. A result is accepted only in a shape ``live_ladder.backtest_consistency`` gives:
  its action and reason belong to its verdict; ``z`` is None exactly for SAMPLE_TOO_SMALL,
  ZERO_VARIANCE and NOT_FINITE (``_unknown`` without z) and a finite float otherwise
  (N_EFF_BELOW_MIN keeps its z); and a BACKTEST_INCONSISTENT ``z`` is below 0, because it is
  below ``z_min`` and ``ConsistencyThresholds`` refuses a ``z_min`` above 0.

Books are never pooled: evidence of another book is REFUSED with ``PaperGateError``, never
filtered, and so is a lineage ref the evidence does not hold. One lineage at a time: the facts
name their lineage (``PaperGateFacts.lineage_ref``) and facts of another lineage are REFUSED, so
another lineage's LE1 or LE13 outputs are never judged here. The ``LineageEvidence`` invariants
(``paper_evidence``: non-empty episodes of at least one trade each, a span that starts and ends
in the episode hours, paper days of that span, counts of those episodes) and the
``PaperEvidence`` invariants (lineages in strictly increasing ref order, a valid
``excluded_hypothetical``) are checked again at the call boundary, so a record forged after its
constructor is refused too. The ``PaperEvidence`` check runs right after the book check, before
any lineage ref is read: it checks every evidence lineage ref as text before the refs are
compared, so a forged ref is a ``PaperGateError``, never a ``TypeError``, and its strict order
refuses a lineage held twice; the gate repeats none of these checks.

R, basis points and counts only: no USD and no equity field. No clock is read: there is no "now"
parameter; the days come from the exchange-clock span of the evidence (M13-08). Every comparison
of Decimal values with a product is done on exact rationals (``Fraction``), so the verdict never
depends on the caller's ambient decimal context.

Thresholds arrive in ``PaperGateThresholds`` as explicit, validated arguments with no default:
``promo.paper.min_trades`` (100), ``.min_n_eff`` (80), ``.min_days`` (14), ``.min_regimes`` (2),
``.eprocess_alpha`` (0.05), ``.elond`` (true) and ``.slip_ratio_max`` (1.5). The eighth key of the
BT21 list, ``promo.paper.backtest_consistency_z`` (-2.33), is not read here: it lands in
``live_ladder.ConsistencyThresholds.z_min``, and it reaches this gate only through the
``ConsistencyResult`` that ``live_ladder.backtest_consistency`` produces with it. Debt: these keys
are not registered in the settings registry yet; the caller that reads them is a later task.

Input Decimals: the leading digit of each is at most ``10**DECIMAL_EXPONENT_LIMIT`` (its adjusted
exponent) and its quantum at least ``10**-DECIMAL_EXPONENT_LIMIT`` (its exponent). The two bound
its exact rational, so its digit count is bounded too (at most ``2 * DECIMAL_EXPONENT_LIMIT + 1``)
without a separate digit limit: a value up to that bound, such as an e-value of 1e88 in the LE1
output form (quantized to 1E-12, learning plan LE1), is judged exactly, not refused. A value
above the magnitude bound is refused, with ONE exception: a positive ``e_value`` whose adjusted
exponent is above ``DECIMAL_EXPONENT_LIMIT`` (a long, strongly positive lineage reaches it) is
judged as meeting both e-process tests, not refused. Derivation: such an e-value is at least
``10**(DECIMAL_EXPONENT_LIMIT + 1)``; ``eprocess_alpha`` is positive with an exponent of at least
``-DECIMAL_EXPONENT_LIMIT``, so it is at least ``10**-DECIMAL_EXPONENT_LIMIT`` and
``e_value * alpha >= 10 >= 1``; the e-LOND threshold has an adjusted exponent of at most
``DECIMAL_EXPONENT_LIMIT``, so it is below ``10**(DECIMAL_EXPONENT_LIMIT + 1) <= e_value``. That
is decided by ``adjusted()`` alone, never by building a ``Fraction`` of the huge value (an
integer with as many digits as its exponent). A zero above the magnitude bound (``0E+1001``) is
not large and stays refused; a negative, non-finite or too-small-exponent e-value stays refused.
Only the e-value has this exception: every other input above the bound is refused, the e-LOND
threshold included, and the derivation above relies on that.

Caller obligations (stated, not hidden; for the composition owner):

* A lineage with no counted paper trade yet (no rows, or HYPOTHETICAL shadow rows only) is absent
  from ``build_episodes``' result, so this gate refuses it as an unknown ``lineage_ref``. The
  caller must tell such a lineage (nothing to judge yet; TRADES would not be met) from a lineage
  ref it does not know BEFORE it calls ``evaluate_paper_gate``.
* With ``promo.paper.elond`` false an ``elond_threshold`` is refused, never silently ignored. A
  caller that always forwards LE1's ``ELondBudget`` threshold must drop it (pass None) while the
  key is false.
* The facts must be the measurements of the judged lineage: the gate refuses facts that name
  another lineage, but it cannot see whether the values themselves were computed for it.

Debts stated, not hidden:

* LE1 (``learn_stats``, not on this base) computes ``n_eff`` (Kish / DEFF / HAC over the
  ``episode_values`` and ``episode_clusters`` of the evidence), the e-process on clipped net R at
  2x stress and the e-LOND budget (``ELondBudget``). This module implements NONE of them: they are
  inputs.
* LE13 computes the M§37 vetoes against the champion of the niche (drawdown, CVaR95, cost drag,
  stability and regime robustness, each no worse than 10% relative) and the paired primary LCB.
  This module implements neither: ``vetoes_hold`` and ``paired_lcb_r`` are inputs.
* Overlap flagged for the integrating owner: ``origin/claude/p16-lane``
  ``src/trader_domain/promo_criteria.py`` grades the gate ``paper_to_shadow`` with the plan 5.9
  PAPER-forward floors (``TEMPLATE_PLAN59``: 100 trades, 14 days, 2 regimes) and the same
  absolute e-process test ``e * alpha >= 1`` (alpha ``1 - promo.ci_level`` there, the separate key
  ``promo.paper.eprocess_alpha`` here). The two must be reconciled to one source of these numbers
  when the lanes meet; this module does not import or duplicate its policy mapping.

Pure L0: no I/O, no clock, no randomness.
"""

import math
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_domain.live_ladder import (
    ConsistencyAction,
    ConsistencyReason,
    ConsistencyResult,
    ConsistencyVerdict,
)
from trader_domain.paper_evidence import LineageEvidence, PaperEvidence
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.risk_intent import RiskBook

MAX_COUNT: Final = 10**12
MAX_REF_LENGTH: Final = 200
DECIMAL_EXPONENT_LIMIT: Final = 1000
"""An input Decimal's adjusted exponent is at most ``DECIMAL_EXPONENT_LIMIT`` and its exponent at
least ``-DECIMAL_EXPONENT_LIMIT``, so its exact rational stays small (module docstring)."""
ELOND_MIN_THRESHOLD_TIMES_ALPHA: Final = 2
"""Every e-LOND threshold ``1/alpha_j`` is at least ``2/alpha`` (``alpha_j <= alpha/2``)."""

_ZERO: Final = Decimal(0)


class PaperGateError(ValueError):
    """An input the PaperGate refuses: another book, an unknown lineage, a malformed record."""


class PaperGateItem(StrEnum):
    """The PAPER-forward items, in their fixed order."""

    TRADES = "TRADES"
    N_EFF = "N_EFF"
    PAPER_DAYS = "PAPER_DAYS"
    REGIMES = "REGIMES"
    E_PROCESS = "E_PROCESS"
    CHAMPION = "CHAMPION"
    SLIPPAGE = "SLIPPAGE"
    PROTECTION_INCIDENTS = "PROTECTION_INCIDENTS"
    BACKTEST_CONSISTENCY = "BACKTEST_CONSISTENCY"


PAPER_GATE_ITEMS: Final = tuple(PaperGateItem)


class PaperGateReason(StrEnum):
    """Why an item has its status."""

    MET = "MET"
    NOT_REQUIRED = "NOT_REQUIRED"
    NOT_MET = "NOT_MET"
    BACKTEST_INCONSISTENT = "BACKTEST_INCONSISTENT"
    NOT_MEASURED = "NOT_MEASURED"
    INCONCLUSIVE = "INCONCLUSIVE"
    """The consistency check ran and could not decide (its UNKNOWN)."""


_Outcome = tuple[ReadinessStatus, PaperGateReason]
_MET: Final[_Outcome] = (ReadinessStatus.PASS, PaperGateReason.MET)
_NOT_REQUIRED: Final[_Outcome] = (ReadinessStatus.PASS, PaperGateReason.NOT_REQUIRED)
_NOT_MET: Final[_Outcome] = (ReadinessStatus.FAIL, PaperGateReason.NOT_MET)
_INCONSISTENT: Final[_Outcome] = (ReadinessStatus.FAIL, PaperGateReason.BACKTEST_INCONSISTENT)
_NOT_MEASURED: Final[_Outcome] = (ReadinessStatus.UNKNOWN, PaperGateReason.NOT_MEASURED)
_INCONCLUSIVE: Final[_Outcome] = (ReadinessStatus.UNKNOWN, PaperGateReason.INCONCLUSIVE)

_PLAIN: Final = frozenset({_MET, _NOT_MET, _NOT_MEASURED})
_ALLOWED: Final = MappingProxyType(
    {
        **dict.fromkeys(PAPER_GATE_ITEMS, _PLAIN),
        PaperGateItem.CHAMPION: _PLAIN | {_NOT_REQUIRED},
        PaperGateItem.BACKTEST_CONSISTENCY: frozenset(
            {_MET, _INCONSISTENT, _NOT_MEASURED, _INCONCLUSIVE}
        ),
    }
)
"""The (status, reason) pairs each item may carry."""

_NO_Z_REASONS: Final = frozenset(
    {
        ConsistencyReason.SAMPLE_TOO_SMALL,
        ConsistencyReason.ZERO_VARIANCE,
        ConsistencyReason.NOT_FINITE,
    }
)
"""The reasons ``live_ladder.backtest_consistency`` gives without a z (``_z_or_reason``)."""

_CONSISTENCY_OUTCOMES: Final = MappingProxyType(
    {
        ConsistencyVerdict.CONSISTENT: _MET,
        ConsistencyVerdict.BACKTEST_INCONSISTENT: _INCONSISTENT,
        ConsistencyVerdict.UNKNOWN: _INCONCLUSIVE,
    }
)
_CONSISTENCY_SHAPES: Final = MappingProxyType(
    {
        ConsistencyVerdict.CONSISTENT: (
            ConsistencyAction.NONE,
            frozenset({ConsistencyReason.Z_AT_OR_ABOVE_MIN}),
        ),
        ConsistencyVerdict.BACKTEST_INCONSISTENT: (
            ConsistencyAction.THROTTLE,
            frozenset({ConsistencyReason.Z_BELOW_MIN}),
        ),
        ConsistencyVerdict.UNKNOWN: (
            ConsistencyAction.NONE,
            frozenset(
                {
                    ConsistencyReason.SAMPLE_TOO_SMALL,
                    ConsistencyReason.ZERO_VARIANCE,
                    ConsistencyReason.NOT_FINITE,
                    ConsistencyReason.N_EFF_BELOW_MIN,
                }
            ),
        ),
    }
)
"""What ``live_ladder.backtest_consistency`` produces for each verdict: (action, reasons)."""


# ---------------------------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------------------------


def _text(value: object, name: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_LENGTH
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        raise PaperGateError(f"{name} must be a non-empty printable text without spaces")


def _count(value: object, name: str, *, optional: bool = True) -> None:
    if value is None and optional:
        return
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise PaperGateError(f"{name} must be an int from 0 to {MAX_COUNT}")


def _decimal(
    value: object,
    name: str,
    *,
    optional: bool = True,
    minimum: Decimal | None = None,
    positive: bool = False,
    judged_above_bound: bool = False,
) -> None:
    if value is None:
        if optional:
            return
        raise PaperGateError(f"{name} is required")
    if type(value) is not Decimal or not value.is_finite():
        raise PaperGateError(f"{name} must be a finite Decimal")
    # The adjusted exponent (O(1)) before the digits are read; there is no separate digit limit.
    # Only a nonzero e-value may be above it: judged, not refused (module docstring). A zero is
    # not large; a negative e-value is refused by ``minimum`` below.
    above = value.adjusted() > DECIMAL_EXPONENT_LIMIT
    if above and (not judged_above_bound or value.is_zero()):
        raise PaperGateError(f"{name} is above the Decimal magnitude bound of the gate")
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -DECIMAL_EXPONENT_LIMIT:
        raise PaperGateError(f"{name} is below the Decimal quantum bound of the gate")
    if minimum is not None and value < minimum:
        raise PaperGateError(f"{name} must be at least {minimum}")
    if positive and value <= 0:
        raise PaperGateError(f"{name} must be positive")


def _flag(value: object, name: str) -> None:
    if value is not None and type(value) is not bool:
        raise PaperGateError(f"{name} must be a bool")


def _check_consistency(result: object) -> None:
    """A ``ConsistencyResult`` with the exact shape ``live_ladder.backtest_consistency`` gives."""
    if result is None:
        return
    if type(result) is not ConsistencyResult:
        raise PaperGateError("consistency must be a live_ladder.ConsistencyResult")
    if (
        type(result.verdict) is not ConsistencyVerdict
        or type(result.action) is not ConsistencyAction
        or type(result.reason) is not ConsistencyReason
    ):
        raise PaperGateError("consistency must carry its own verdict, action and reason enums")
    action, reasons = _CONSISTENCY_SHAPES[result.verdict]
    if result.action is not action or result.reason not in reasons:
        raise PaperGateError("the consistency action or reason does not belong to its verdict")
    z = result.z
    if result.reason in _NO_Z_REASONS:
        if z is not None:
            raise PaperGateError("this consistency reason carries no z")
        return
    if type(z) is not float or not math.isfinite(z):
        raise PaperGateError("the consistency z must be a finite float")
    if result.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT and not z < 0:
        raise PaperGateError("a BACKTEST_INCONSISTENT z is below z_min, so below 0")


# ---------------------------------------------------------------------------------------------
# Input records
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PaperGateThresholds:
    """The human-owned thresholds, each named after its key; none has a default here."""

    min_trades: int
    """``promo.paper.min_trades`` (plan value 100)."""
    min_n_eff: Decimal
    """``promo.paper.min_n_eff`` (80)."""
    min_days: int
    """``promo.paper.min_days`` (14), whole exchange days."""
    min_regimes: int
    """``promo.paper.min_regimes`` (2)."""
    eprocess_alpha: Decimal
    """``promo.paper.eprocess_alpha`` (0.05), in the open interval (0, 1)."""
    elond: bool
    """``promo.paper.elond`` (true): the e-LOND threshold applies as well."""
    slip_ratio_max: Decimal
    """``promo.paper.slip_ratio_max`` (1.5), positive."""

    def __post_init__(self) -> None:
        for name in ("min_trades", "min_days", "min_regimes"):
            _count(getattr(self, name), name, optional=False)
        _decimal(self.min_n_eff, "min_n_eff", optional=False, minimum=_ZERO)
        _decimal(self.eprocess_alpha, "eprocess_alpha", optional=False, positive=True)
        if self.eprocess_alpha >= 1:
            raise PaperGateError("eprocess_alpha must be below 1")
        if type(self.elond) is not bool:
            raise PaperGateError("elond must be a bool")
        _decimal(self.slip_ratio_max, "slip_ratio_max", optional=False, positive=True)


@dataclass(frozen=True, slots=True)
class PaperGateFacts:
    """The measured inputs of ONE lineage that do not come from the evidence. ``None`` means
    "not measured"."""

    lineage_ref: str
    """The lineage these measurements belong to; facts of another lineage are refused."""
    n_eff: Decimal | None
    """LE1's effective number of independent episodes (>= 0)."""
    distinct_regimes: int | None
    """How many distinct regime buckets the lineage's paper trades covered."""
    e_value: Decimal | None
    """LE1's e-process value on clipped net R at 2x stress (>= 0)."""
    elond_threshold: Decimal | None
    """LE1 ``ELondBudget``'s current threshold ``1/alpha_j`` (only with ``elond`` true)."""
    champion_ref: str | None
    """The champion of the niche; None when there is no champion."""
    vetoes_hold: bool | None
    """LE13's M§37 vetoes against that champion (only with a champion)."""
    paired_lcb_r: Decimal | None
    """LE13's paired primary lower bound against that champion, in R (only with a champion)."""
    paper_slippage_bps: Decimal | None
    """The observed paper slippage; negative is price improvement."""
    model_slippage_bps: Decimal | None
    """The model's slippage for the same fills (>= 0)."""
    protection_incidents: int | None
    consistency: ConsistencyResult | None
    """``live_ladder.backtest_consistency`` of the lineage's forward sample."""

    def __post_init__(self) -> None:
        _text(self.lineage_ref, "lineage_ref")
        _decimal(self.n_eff, "n_eff", minimum=_ZERO)
        _count(self.distinct_regimes, "distinct_regimes")
        _decimal(self.e_value, "e_value", minimum=_ZERO, judged_above_bound=True)
        # Never judged above the bound: an e-value above it meets the e-LOND test only because
        # every threshold is below 10**(DECIMAL_EXPONENT_LIMIT + 1) (module docstring).
        _decimal(self.elond_threshold, "elond_threshold", positive=True)
        if self.champion_ref is None:
            if self.vetoes_hold is not None or self.paired_lcb_r is not None:
                raise PaperGateError("vetoes and a paired LCB exist only against a champion")
        else:
            _text(self.champion_ref, "champion_ref")
        _flag(self.vetoes_hold, "vetoes_hold")
        _decimal(self.paired_lcb_r, "paired_lcb_r")
        _decimal(self.paper_slippage_bps, "paper_slippage_bps")
        _decimal(self.model_slippage_bps, "model_slippage_bps", minimum=_ZERO)
        _count(self.protection_incidents, "protection_incidents")
        _check_consistency(self.consistency)


# ---------------------------------------------------------------------------------------------
# The verdict
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PaperGateItemResult:
    """The verdict of one item."""

    item: PaperGateItem
    status: ReadinessStatus
    reason: PaperGateReason

    def __post_init__(self) -> None:
        if (
            type(self.item) is not PaperGateItem
            or type(self.status) is not ReadinessStatus
            or type(self.reason) is not PaperGateReason
        ):
            raise PaperGateError("an item result carries its own item, status and reason enums")


def overall_gate_status(items: tuple[PaperGateItemResult, ...]) -> ReadinessStatus:
    """PASS only when every item is PASS; else FAIL when any failed; else UNKNOWN."""
    statuses = [result.status for result in items]
    if statuses and all(status is ReadinessStatus.PASS for status in statuses):
        return ReadinessStatus.PASS
    if ReadinessStatus.FAIL in statuses:
        return ReadinessStatus.FAIL
    return ReadinessStatus.UNKNOWN


@dataclass(frozen=True, slots=True)
class PaperGateVerdict:
    """Every item once, in order, the overall verdict they give and the THROTTLE flag.

    DATA for LE13, never a lock (see the module docstring). A record that omits or reorders an
    item, pairs an item with a status or reason it cannot have, carries an overall verdict other
    than the one its items give, or a ``throttle`` that is not exactly "the BACKTEST consistency
    item failed", cannot be constructed.
    """

    lineage_ref: str
    items: tuple[PaperGateItemResult, ...]
    overall: ReadinessStatus
    throttle: bool
    """True exactly when the consistency check said BACKTEST_INCONSISTENT (its THROTTLE)."""

    def __post_init__(self) -> None:
        _text(self.lineage_ref, "lineage_ref")
        if type(self.items) is not tuple or any(
            type(result) is not PaperGateItemResult for result in self.items
        ):
            raise PaperGateError("items must be a tuple of PaperGateItemResult")
        for result in self.items:
            PaperGateItemResult.__post_init__(result)
        if tuple(result.item for result in self.items) != PAPER_GATE_ITEMS:
            raise PaperGateError("a verdict holds every PaperGate item once, in order")
        for result in self.items:
            if (result.status, result.reason) not in _ALLOWED[result.item]:
                raise PaperGateError("an item status or reason does not belong to its item")
        if type(self.overall) is not ReadinessStatus:
            raise PaperGateError("overall must be a ReadinessStatus")
        if self.overall is not overall_gate_status(self.items):
            raise PaperGateError("the overall verdict must be the one the items give")
        if type(self.throttle) is not bool:
            raise PaperGateError("throttle must be a bool")
        if self.throttle is not (self.items[-1].status is ReadinessStatus.FAIL):
            raise PaperGateError("throttle is set exactly when the BACKTEST consistency failed")


# ---------------------------------------------------------------------------------------------
# The items
# ---------------------------------------------------------------------------------------------


def _judge(*, met: bool) -> _Outcome:
    return _MET if met else _NOT_MET


def _at_least(value: int | Decimal | None, minimum: int | Decimal) -> _Outcome:
    if value is None:
        return _NOT_MEASURED
    return _judge(met=Fraction(value) >= Fraction(minimum))


def _e_process(facts: PaperGateFacts, thresholds: PaperGateThresholds) -> _Outcome:
    e_value, threshold = facts.e_value, facts.elond_threshold
    if e_value is None:
        return _NOT_MEASURED
    # Above the magnitude bound (only a positive e-value gets there, PaperGateFacts) both tests
    # hold; decided by adjusted() alone, never by a Fraction of the huge value (module docstring).
    above = e_value.adjusted() > DECIMAL_EXPONENT_LIMIT
    if not above and Fraction(e_value) * Fraction(thresholds.eprocess_alpha) < 1:
        return _NOT_MET
    if not thresholds.elond:
        return _MET
    if threshold is None:
        return _NOT_MEASURED
    return _judge(met=above or Fraction(e_value) >= Fraction(threshold))


def _champion(facts: PaperGateFacts) -> _Outcome:
    if facts.champion_ref is None:
        return _NOT_REQUIRED
    lcb = facts.paired_lcb_r
    if facts.vetoes_hold is False or (lcb is not None and lcb <= 0):
        return _NOT_MET
    if facts.vetoes_hold is None or lcb is None:
        return _NOT_MEASURED
    return _MET


def _slippage(facts: PaperGateFacts, thresholds: PaperGateThresholds) -> _Outcome:
    paper, model = facts.paper_slippage_bps, facts.model_slippage_bps
    if paper is None or model is None:
        return _NOT_MEASURED
    return _judge(met=Fraction(paper) <= Fraction(thresholds.slip_ratio_max) * Fraction(model))


def _incidents(facts: PaperGateFacts) -> _Outcome:
    if facts.protection_incidents is None:
        return _NOT_MEASURED
    return _judge(met=facts.protection_incidents == 0)


def _consistency(facts: PaperGateFacts) -> _Outcome:
    if facts.consistency is None:
        return _NOT_MEASURED
    return _CONSISTENCY_OUTCOMES[facts.consistency.verdict]


def _throttle(facts: PaperGateFacts) -> bool:
    result = facts.consistency
    return result is not None and result.action is ConsistencyAction.THROTTLE


# ---------------------------------------------------------------------------------------------
# Refusals at the call boundary
# ---------------------------------------------------------------------------------------------


def _check_lineage(lineage: LineageEvidence) -> None:
    """The ``LineageEvidence`` invariants, checked again at the call boundary: the consumed
    counts and days agree with the lineage's own episodes and exchange span, even for a record
    changed after its constructor."""
    try:
        LineageEvidence.__post_init__(lineage)
    except ValueError as error:
        raise PaperGateError(f"the lineage evidence is malformed: {error}") from error


def _check_evidence(evidence: PaperEvidence) -> None:
    """The ``PaperEvidence`` invariants (a tuple of exact ``LineageEvidence``, each ref checked as
    text before the refs are compared, the refs in strictly increasing order, so each lineage
    once, and a valid ``excluded_hypothetical``), checked again at the call boundary, even for a
    record changed after its constructor."""
    try:
        PaperEvidence.__post_init__(evidence)
    except ValueError as error:
        raise PaperGateError(f"the paper evidence is malformed: {error}") from error


def _paper_lineage(evidence: object, lineage_ref: object) -> LineageEvidence:
    """The one lineage of PAPER evidence that is judged; another book is refused, not filtered."""
    if type(evidence) is not PaperEvidence:
        raise PaperGateError("evidence must be a paper_evidence.PaperEvidence")
    if evidence.book is not RiskBook.PAPER:
        raise PaperGateError(
            f"books are never pooled: the PaperGate reads PAPER evidence, not {evidence.book!r}"
        )
    # Before any lineage ref is read: the evidence check refuses a forged lineages container, a
    # forged ref (as text, before the refs are compared: a PaperGateError, never a TypeError) and
    # a lineage held twice (the strict ref order). The gate repeats none of it (lesson 46: a
    # second, equivalent check has no mutant that bites).
    _check_evidence(evidence)
    _text(lineage_ref, "lineage_ref")
    lineages = evidence.lineages
    found = [lineage for lineage in lineages if lineage.lineage_ref == lineage_ref]
    if not found:
        raise PaperGateError(
            f"unknown lineage_ref {lineage_ref!r}: the evidence does not hold it (a lineage with"
            " no counted paper trade is absent too; the caller tells the two apart)"
        )
    _check_lineage(found[0])
    return found[0]


def _check_elond_threshold(facts: PaperGateFacts, thresholds: PaperGateThresholds) -> None:
    threshold = facts.elond_threshold
    if threshold is None:
        return
    if not thresholds.elond:
        raise PaperGateError("an e-LOND threshold is given while promo.paper.elond is false")
    if Fraction(threshold) * Fraction(thresholds.eprocess_alpha) < ELOND_MIN_THRESHOLD_TIMES_ALPHA:
        raise PaperGateError("an e-LOND threshold is at least 2/alpha; this one is below it")


def evaluate_paper_gate(
    evidence: PaperEvidence,
    lineage_ref: str,
    facts: PaperGateFacts,
    thresholds: PaperGateThresholds,
) -> PaperGateVerdict:
    """Judge every PaperGate item of one PAPER lineage; pure, no clock, no I/O.

    Raises:
        PaperGateError: evidence of another book, a lineage ref the evidence does not hold,
            facts of another lineage, a record that is not its exact type or is malformed
            (the evidence, the judged lineage, the facts and the thresholds are checked again
            here, including a record forged outside its constructor), or an e-LOND threshold
            the key refuses.
    """
    if type(facts) is not PaperGateFacts or type(thresholds) is not PaperGateThresholds:
        raise PaperGateError("evaluate_paper_gate takes PaperGateFacts and PaperGateThresholds")
    PaperGateFacts.__post_init__(facts)
    PaperGateThresholds.__post_init__(thresholds)
    lineage = _paper_lineage(evidence, lineage_ref)
    if facts.lineage_ref != lineage_ref:
        raise PaperGateError(
            f"the facts are of lineage {facts.lineage_ref!r}, not of the judged {lineage_ref!r}:"
            " another lineage's inputs are never judged here"
        )
    _check_elond_threshold(facts, thresholds)
    outcomes: dict[PaperGateItem, _Outcome] = {
        PaperGateItem.TRADES: _at_least(lineage.trade_count, thresholds.min_trades),
        PaperGateItem.N_EFF: _at_least(facts.n_eff, thresholds.min_n_eff),
        PaperGateItem.PAPER_DAYS: _at_least(lineage.paper_days, thresholds.min_days),
        PaperGateItem.REGIMES: _at_least(facts.distinct_regimes, thresholds.min_regimes),
        PaperGateItem.E_PROCESS: _e_process(facts, thresholds),
        PaperGateItem.CHAMPION: _champion(facts),
        PaperGateItem.SLIPPAGE: _slippage(facts, thresholds),
        PaperGateItem.PROTECTION_INCIDENTS: _incidents(facts),
        PaperGateItem.BACKTEST_CONSISTENCY: _consistency(facts),
    }
    items = tuple(PaperGateItemResult(item, *outcomes[item]) for item in PAPER_GATE_ITEMS)
    return PaperGateVerdict(
        lineage_ref=lineage_ref,
        items=items,
        overall=overall_gate_status(items),
        throttle=_throttle(facts),
    )
