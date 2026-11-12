"""Absolute gate criteria and the persistence kernel of the promotion policy (L0; plan LE13e).

"Given the owner's policy values, the evidence summary of one version, its timing and its
persistence count: does this version pass the absolute criteria of one gate of LEARNING_RESEARCH
8.3 now, and has it passed them in enough consecutive evaluations?" A pure reducer over values
the caller supplies. It reads no clock and no file, stores nothing and registers no setting key;
it imports the standard library and the sibling verdict kernel ``trader_domain.promo_gate`` (for
``RowOutcome``, ``GateRefusal`` and ``PromoGateError``) only. Times are integer nanoseconds,
numbers are ``Decimal``.

* Gates. The closed set ``Gate`` of LR 8.3 (``lab_to_paper``, ``observe_to_paper``,
  ``paper_to_shadow``, ``shadow_to_controlled_live``, ``controlled_live_to_full_live``), spelt as
  the LR-32 register of ``trader_domain.promo_pin`` spells them. Each gate grades
  ``promo.gate.<gate>.<item>`` for the seven items of the 8.3 table: the floors ``min_trades``,
  ``min_days`` and ``min_distinct_regimes``, then ``min_expectancy_lcb_R``,
  ``max_drawdown_fraction``, ``max_slippage_model_error`` and ``max_unresolved_incidents``.
  ``lab_to_paper`` also grades the ten items of ``promo.gate.lab_to_paper.require.<item>`` (8.3
  key table and plan 5.9 LAB to PAPER). ``paper_to_shadow`` also grades the PAPER forward absolute
  test of plan 5.9: the e-value of the version's e-process (an input; LE1 owns the e-process) must
  satisfy ``e >= 1 / alpha`` with ``alpha = 1 - promo.ci_level`` (the level the verdict kernel
  uses), written without a division as ``e * alpha >= 1`` and computed exactly.
* Floors (LR-16 and the 8.2 flowchart). Each of ``min_trades``, ``min_days`` and
  ``min_distinct_regimes`` is graded at ``max(policy value, inv.evidence.min_n_floor)``; the floor
  is an argument (class C, never a policy key). A lower policy value is accepted and has no
  effect.
* Waivers (LR-25). The policy value ``NOT_REQUIRED`` waives a waivable criterion: its row is
  ``NOT_APPLIED`` with ``waived`` set, so the waiver is recorded with the evaluation. The
  floor-protected items (the three floors, ``promo.ci_level``, ``promo.persistence_windows``, the
  dwell and the cooldown) refuse the waiver with ``WaiverRefusedError``, a ``PromoGateError`` of
  code ``SYS.POLICY_INCOMPLETE`` naming the key: a protected item without a number leaves the
  policy incomplete. The waivable set is the same as ``promo_pin.REGISTER`` marks waivable.
* Missing keys. ``required_keys(gate)`` is the closed list of keys one gate consumes. A missing
  key, a value of another type or a value outside its domain is refused with
  ``SYS.POLICY_INCOMPLETE`` naming the first bad key in that order; no key has a default here.
  Counts and seconds are integral ``Decimal`` values, as the policy mapping of ``promo_pin``
  holds them. The exact quantities derived from a policy value (``min_days`` in nanoseconds,
  ``alpha = 1 - promo.ci_level``) are computed when the policy is read, so a value the exact
  context cannot hold is refused the same way, naming its key, before dwell and grading. The
  dwell and the cooldown in nanoseconds and ``promo.persistence_windows`` are bounded by the
  int64 domain, ``2**63 - 1``, of the nanosecond times and of the window count (the analogy is
  ``market_models.MAX_INT64``; not imported), with exact ``Decimal`` comparisons made before
  ``int()``: a value beyond it is refused the same way, naming its key, and is never expanded
  into an unbounded integer.
* Domains. COUNT is an integral value of at least 0, NONNEGATIVE a value of at least 0,
  FRACTION a value in [0, 1] and ANY any finite value. FRACTION holds a probability or a share:
  ``baseline_p`` (the p-value of the random-entry permutation test, LR 6.2, plan 5.9),
  ``pbo_max`` (the Probability of Backtest Overfitting, LR 6.3), ``wf_positive_window_fraction``
  (the share of walk-forward windows with positive expectancy, LR 6.2, plan 5.9 "walk-forward
  positive-window share"), ``mc_drawdown_pctl_fraction``, ``dsr_min`` (the Deflated Sharpe
  Ratio is a probability, Phi of a z-statistic; PLAN LE12 records its formula and the paper's
  worked example, DSR 0.9004, as verified and reproduced, which supersedes the
  REQUIRES_VERIFICATION mark of LR-M03) and ``max_drawdown_fraction``. The gate's drawdown is a
  stage-book drawdown as a share of its peak: LR 8.1 vetoes the maximum drawdown on stage-book
  equity, and LR-45 takes the stage-book drawdown of a live tier on ``E_base`` plus the
  version's cumulative net PnL, so one fraction means the same relative loss at any c; a share
  of a peak lies in [0, 1]. The account-wide ``(HWM - E) / HWM`` of RISK_PORTFOLIO RK-L13 and the
  domain (0, 1] of the registered ``risk.limits.max_drawdown_fraction`` are the analogy only,
  not the source. Two ratios whose range the documents do not fix stay ANY, by reading and not
  by guess: ``wf_degradation_ratio`` (LR-A9 reads it as the minimum retained out-of-sample
  fraction, and out-of-sample can retain more than in-sample or turn negative) and
  ``param_stability_ratio`` (LR 6.2 names a grid neighbourhood test with no formula; the Lab of
  LE12 owns it). ``max_slippage_model_error`` is a relative error and stays NONNEGATIVE.
* Dwell and cooldown (8.2). Before any criterion is graded: the version must have held its stage
  for ``promo.min_dwell_s.<stage>`` (0 for a stage without a dwell key) and, after a demotion,
  ``promo.cooldown_s.after_demotion`` must have elapsed. Otherwise the evaluation is HOLD with
  ``PROMO.DWELL_NOT_MET``, no row is graded and the persistence count is kept.
* Persistence (8.2). An evaluation whose criteria all pass adds one to the count when it is a
  counted evaluation (``counted``, decided by ``promo_pin.counts_toward_persistence``); a
  refreshing one keeps it. Any failed criterion resets the count to zero. The gate is PASSED only
  when the count reaches ``promo.persistence_windows``; before that it is HOLD with
  ``PERSISTENCE_PENDING``.

``TEMPLATE_LR83`` is the 8.3 starting template (with the 8.5 cooldown) as a policy mapping;
``TEMPLATE_PLAN59`` applies the plan 5.9 PAPER forward numbers (100 trades, 14 days, 2 regimes)
to ``paper_to_shadow``. Both are proposed defaults the owner adopts or changes, never fallbacks.

Two design readings for the integrated review (review p16 r2, gate-criteria-r2b):

* ``inv.evidence.min_n_floor`` raises all three floor items, not only ``min_trades``: the 8.2
  flowchart applies "max of policy value and inv.evidence.min_n_floor" to the floors, and the
  slice took ``min_days`` (in days) and ``min_distinct_regimes`` as floors too. A floor of 30
  therefore also demands 30 days and 30 regimes, which no 8.3 template row reaches. Pinned by
  ``test_each_floor_is_the_max_of_the_policy_value_and_the_evidence_floor``.
* The PAPER forward alpha is ``1 - promo.ci_level``, not a fixed 0.05: plan 5.9's alpha 0.05
  equals it only at the template level 0.95. Pinned by
  ``test_the_e_value_level_follows_the_interval_level``.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DecimalException,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    Rounded,
)
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NoReturn

from trader_domain.promo_gate import GateRefusal, PromoGateError, RowOutcome

__all__ = [
    "CI_LEVEL_KEY",
    "COOLDOWN_KEY",
    "DAY_NS",
    "DWELL_KEY_PREFIX",
    "MIN_N_FLOOR_KEY",
    "NOT_REQUIRED",
    "NS_PER_SECOND",
    "PERSISTENCE_KEY",
    "REQUIRE_ITEMS",
    "TEMPLATE_LR83",
    "TEMPLATE_PLAN59",
    "Gate",
    "GateCode",
    "GateCriterion",
    "GateCriterionRow",
    "GateEvaluation",
    "GateEvidence",
    "GateStatus",
    "GateTiming",
    "WaiverRefusedError",
    "advance_persistence",
    "evaluate_gate",
    "required_keys",
]

NOT_REQUIRED: Final = "NOT_REQUIRED"
NS_PER_SECOND: Final = 1_000_000_000
DAY_NS: Final = 86_400 * NS_PER_SECOND
CI_LEVEL_KEY: Final = "promo.ci_level"
PERSISTENCE_KEY: Final = "promo.persistence_windows"
COOLDOWN_KEY: Final = "promo.cooldown_s.after_demotion"
DWELL_KEY_PREFIX: Final = "promo.min_dwell_s."
MIN_N_FLOOR_KEY: Final = "inv.evidence.min_n_floor"
"""The class C floor (LR-16). Passed as an argument; named in an ``INPUT`` refusal only."""

_EXACT: Final = Context(
    prec=4096,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact, Rounded],
)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_MAX_INT64: Final = 2**63 - 1
"""The int64 domain of the nanosecond times and of the window count
(``promo.persistence_windows``); the analogy is ``market_models.MAX_INT64``."""


class WaiverRefusedError(PromoGateError):
    """``NOT_REQUIRED`` on a floor-protected key (LR-25): the policy is incomplete there."""

    __slots__ = ()

    def __init__(self, key: str) -> None:
        super().__init__(GateRefusal.POLICY_INCOMPLETE, key)


def _refuse(code: GateRefusal, key: str | None = None) -> NoReturn:
    raise PromoGateError(code, key)


class Gate(StrEnum):
    """The closed set of gates of LR 8.3, in rung order."""

    LAB_TO_PAPER = "lab_to_paper"
    OBSERVE_TO_PAPER = "observe_to_paper"
    PAPER_TO_SHADOW = "paper_to_shadow"
    SHADOW_TO_CONTROLLED_LIVE = "shadow_to_controlled_live"
    CONTROLLED_LIVE_TO_FULL_LIVE = "controlled_live_to_full_live"


_HELD_STAGE: Final = MappingProxyType(
    {
        Gate.LAB_TO_PAPER: "LAB",
        Gate.OBSERVE_TO_PAPER: "OBSERVE",
        Gate.PAPER_TO_SHADOW: "PAPER",
        Gate.SHADOW_TO_CONTROLLED_LIVE: "SHADOW",
        Gate.CONTROLLED_LIVE_TO_FULL_LIVE: "CONTROLLED_LIVE",
    }
)
"""The stage a version holds while it waits at each gate (the gate's ``<from>``)."""
_DWELL_STAGES: Final = ("PAPER", "SHADOW", "CONTROLLED_LIVE")
"""The stages with a ``promo.min_dwell_s.<stage>`` key (LR 8.3)."""


class GateCriterion(StrEnum):
    """The named criterion rows of a gate evaluation (the 8.3 item names)."""

    MIN_TRADES = "min_trades"
    MIN_DAYS = "min_days"
    MIN_DISTINCT_REGIMES = "min_distinct_regimes"
    MIN_EXPECTANCY_LCB_R = "min_expectancy_lcb_R"
    MAX_DRAWDOWN_FRACTION = "max_drawdown_fraction"
    MAX_SLIPPAGE_MODEL_ERROR = "max_slippage_model_error"
    MAX_UNRESOLVED_INCIDENTS = "max_unresolved_incidents"
    OOS_EXPECTANCY_LCB_R = "oos_expectancy_lcb_R"
    WF_POSITIVE_WINDOW_FRACTION = "wf_positive_window_fraction"
    WF_DEGRADATION_RATIO = "wf_degradation_ratio"
    PARAM_STABILITY_RATIO = "param_stability_ratio"
    STRESS_EXPECTANCY_LCB_R = "stress_expectancy_lcb_R"
    MC_DRAWDOWN_PCTL_FRACTION = "mc_drawdown_pctl_fraction"
    BASELINE_P = "baseline_p"
    DSR_MIN = "dsr_min"
    PBO_MAX = "pbo_max"
    LEAKAGE_FLAGS = "leakage_flags"
    E_VALUE_ABSOLUTE = "e_value_absolute"


class _Domain(StrEnum):
    COUNT = "COUNT"  # an integral value >= 0
    NONNEGATIVE = "NONNEGATIVE"  # a finite value >= 0
    FRACTION = "FRACTION"  # a finite value in [0, 1]: a probability or a share
    ANY = "ANY"  # any finite value


@dataclass(frozen=True, slots=True)
class _Spec:
    """One graded item: its criterion, whether it is a lower bound, waivable, its domain."""

    criterion: GateCriterion
    at_least: bool
    waivable: bool
    domain: _Domain


_FLOORS: Final = (
    GateCriterion.MIN_TRADES,
    GateCriterion.MIN_DAYS,
    GateCriterion.MIN_DISTINCT_REGIMES,
)
"""The floor-protected sample-size items, each graded at max(policy, inv.evidence.min_n_floor)."""

_GATE_SPECS: Final = (
    _Spec(GateCriterion.MIN_TRADES, at_least=True, waivable=False, domain=_Domain.COUNT),
    _Spec(GateCriterion.MIN_DAYS, at_least=True, waivable=False, domain=_Domain.COUNT),
    _Spec(GateCriterion.MIN_DISTINCT_REGIMES, at_least=True, waivable=False, domain=_Domain.COUNT),
    _Spec(GateCriterion.MIN_EXPECTANCY_LCB_R, at_least=True, waivable=True, domain=_Domain.ANY),
    _Spec(
        GateCriterion.MAX_DRAWDOWN_FRACTION,
        at_least=False,
        waivable=True,
        domain=_Domain.FRACTION,
    ),
    _Spec(
        GateCriterion.MAX_SLIPPAGE_MODEL_ERROR,
        at_least=False,
        waivable=True,
        domain=_Domain.NONNEGATIVE,
    ),
    _Spec(
        GateCriterion.MAX_UNRESOLVED_INCIDENTS, at_least=False, waivable=True, domain=_Domain.COUNT
    ),
)
"""The seven items of every 8.3 gate, in table order."""

_REQUIRE_SPECS: Final = (
    _Spec(GateCriterion.OOS_EXPECTANCY_LCB_R, at_least=True, waivable=True, domain=_Domain.ANY),
    _Spec(
        GateCriterion.WF_POSITIVE_WINDOW_FRACTION,
        at_least=True,
        waivable=True,
        domain=_Domain.FRACTION,
    ),
    _Spec(GateCriterion.WF_DEGRADATION_RATIO, at_least=True, waivable=True, domain=_Domain.ANY),
    _Spec(GateCriterion.PARAM_STABILITY_RATIO, at_least=True, waivable=True, domain=_Domain.ANY),
    _Spec(GateCriterion.STRESS_EXPECTANCY_LCB_R, at_least=True, waivable=True, domain=_Domain.ANY),
    _Spec(
        GateCriterion.MC_DRAWDOWN_PCTL_FRACTION,
        at_least=False,
        waivable=True,
        domain=_Domain.FRACTION,
    ),
    _Spec(GateCriterion.BASELINE_P, at_least=False, waivable=True, domain=_Domain.FRACTION),
    _Spec(GateCriterion.DSR_MIN, at_least=True, waivable=True, domain=_Domain.FRACTION),
    _Spec(GateCriterion.PBO_MAX, at_least=False, waivable=True, domain=_Domain.FRACTION),
    _Spec(GateCriterion.LEAKAGE_FLAGS, at_least=False, waivable=True, domain=_Domain.COUNT),
)
"""The ten items of ``promo.gate.lab_to_paper.require`` (8.3 key table), in table order.

Lower bounds (``at_least``) as the LR-32 register reads them (FALLS loosens): the expectancy
bounds, the walk-forward share and retained fraction (LR-A9), parameter stability and the DSR;
upper bounds: the Monte Carlo drawdown percentile, the baseline p, the PBO and the leakage count.
The domains and the two ratios kept ANY are read in the module docstring ("Domains").
"""

REQUIRE_ITEMS: Final = tuple(spec.criterion.value for spec in _REQUIRE_SPECS)


def _gate_key(gate: Gate, criterion: GateCriterion) -> str:
    return f"promo.gate.{gate.value}.{criterion.value}"


def _require_key(criterion: GateCriterion) -> str:
    return f"promo.gate.{Gate.LAB_TO_PAPER.value}.require.{criterion.value}"


def _dwell_key(gate: Gate) -> str | None:
    stage = _HELD_STAGE[gate]
    return f"{DWELL_KEY_PREFIX}{stage}" if stage in _DWELL_STAGES else None


def _specs(gate: Gate) -> tuple[tuple[str, _Spec], ...]:
    rows = tuple((_gate_key(gate, spec.criterion), spec) for spec in _GATE_SPECS)
    if gate is Gate.LAB_TO_PAPER:
        rows += tuple((_require_key(spec.criterion), spec) for spec in _REQUIRE_SPECS)
    return rows


def required_keys(gate: Gate) -> tuple[str, ...]:
    """The closed, ordered list of policy keys ``gate`` consumes; each one is required."""
    if type(gate) is not Gate:
        _refuse(GateRefusal.INPUT)
    keys = [key for key, _ in _specs(gate)]
    if gate is Gate.PAPER_TO_SHADOW:
        keys.append(CI_LEVEL_KEY)
    keys.append(PERSISTENCE_KEY)
    dwell = _dwell_key(gate)
    if dwell is not None:
        keys.append(dwell)
    keys.append(COOLDOWN_KEY)
    return tuple(keys)


# --- reading the policy -------------------------------------------------------------------------


def _is_integral(value: Decimal) -> bool:
    return value == value.to_integral_value()


def _in_domain(value: Decimal, domain: _Domain) -> bool:
    if domain is _Domain.COUNT:
        return value >= _ZERO and _is_integral(value)
    if domain is _Domain.NONNEGATIVE:
        return value >= _ZERO
    if domain is _Domain.FRACTION:
        return _ZERO <= value <= _ONE
    return True


def _read(values: Mapping[str, object], key: str, *, waivable: bool) -> Decimal | None:
    """The finite ``Decimal`` at ``key``, None for a waiver of a waivable key, else a refusal."""
    value = values.get(key)
    if type(value) is str and value == NOT_REQUIRED:
        if waivable:
            return None
        raise WaiverRefusedError(key)
    if type(value) is not Decimal or not value.is_finite():
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _read_number(
    values: Mapping[str, object], key: str, check: Callable[[Decimal], bool]
) -> Decimal:
    value = _read(values, key, waivable=False)
    if value is None or not check(value):
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _days_ns(days: Decimal, key: str) -> Decimal:
    """The ``min_days`` bound in nanoseconds, computed exactly when the policy is read.

    A value the exact context cannot hold (the product overflows, or has more digits than the
    precision) leaves the policy incomplete at ``key``; it is never INEXACT without a key.
    """
    try:
        return _EXACT.multiply(days, Decimal(DAY_NS))
    except DecimalException:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)


def _alpha(ci_level: Decimal) -> Decimal:
    """``alpha = 1 - promo.ci_level``, computed exactly when the policy is read.

    A level whose difference the exact context cannot hold leaves the policy incomplete at
    ``promo.ci_level``.
    """
    try:
        return _EXACT.subtract(_ONE, ci_level)
    except DecimalException:
        _refuse(GateRefusal.POLICY_INCOMPLETE, CI_LEVEL_KEY)


def _int64(value: Decimal, scale: int, key: str) -> int:
    """``value x scale`` as an ``int`` of at most ``2**63 - 1``, bounded before ``int()``.

    ``value`` is integral and at least 0 (checked when read) and ``scale`` is a positive ``int``
    (``NS_PER_SECOND`` for the dwell and the cooldown, 1 for ``promo.persistence_windows``). For
    an integral ``value``, ``value x scale <= 2**63 - 1`` holds exactly when
    ``value <= (2**63 - 1) // scale``; that exact ``Decimal`` comparison is made first, so
    ``int()`` only ever converts a value no larger than ``2**63 - 1``. A larger value
    (``1E+999999999`` among them) leaves the policy incomplete at ``key`` at once.
    """
    if value > Decimal(_MAX_INT64 // scale):
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return int(value) * scale


@dataclass(frozen=True, slots=True)
class _GatePolicy:
    """The policy one gate consumes, read and checked; the ``min_days`` bound is in ns."""

    bounds: tuple[tuple[_Spec, Decimal | None], ...]
    alpha: Decimal | None
    persistence_windows: int
    dwell_ns: int
    cooldown_ns: int


def _gate_policy(gate: Gate, values: Mapping[str, object]) -> _GatePolicy:
    bounds: list[tuple[_Spec, Decimal | None]] = []
    for key, spec in _specs(gate):
        bound = _read(values, key, waivable=spec.waivable)
        if bound is not None and not _in_domain(bound, spec.domain):
            _refuse(GateRefusal.POLICY_INCOMPLETE, key)
        if bound is not None and spec.criterion is GateCriterion.MIN_DAYS:
            bound = _days_ns(bound, key)
        bounds.append((spec, bound))
    alpha = None
    if gate is Gate.PAPER_TO_SHADOW:
        alpha = _alpha(_read_number(values, CI_LEVEL_KEY, lambda v: _ZERO < v < _ONE))
    windows = _read_number(values, PERSISTENCE_KEY, lambda v: v >= _ONE and _is_integral(v))
    persistence_windows = _int64(windows, 1, PERSISTENCE_KEY)
    dwell = _dwell_key(gate)
    dwell_ns = 0
    if dwell is not None:
        dwell_s = _read_number(values, dwell, lambda v: v >= _ZERO and _is_integral(v))
        dwell_ns = _int64(dwell_s, NS_PER_SECOND, dwell)
    cooldown_s = _read_number(values, COOLDOWN_KEY, lambda v: v >= _ZERO and _is_integral(v))
    return _GatePolicy(
        bounds=tuple(bounds),
        alpha=alpha,
        persistence_windows=persistence_windows,
        dwell_ns=dwell_ns,
        cooldown_ns=_int64(cooldown_s, NS_PER_SECOND, COOLDOWN_KEY),
    )


# --- the evidence and the timing ----------------------------------------------------------------


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 0


def _is_optional_number(value: object) -> bool:
    return value is None or (type(value) is Decimal and value.is_finite())


@dataclass(frozen=True, slots=True)
class GateEvidence:
    """The code-produced evidence summary one gate is graded on (an EvidenceSnapshot reduction).

    ``span_ns`` is the time the evidence covers. A ``None`` number fails its criterion (it is
    never read as zero). ``lab`` maps a ``REQUIRE_ITEMS`` name to its observed value; it is
    copied once at construction, the copy is validated and kept as a read-only mapping, so a
    later change to the caller's mapping can neither bypass the check nor change the grade.
    ``e_value`` is the version's e-process value for the PAPER forward test.
    """

    trades: int
    span_ns: int
    distinct_regimes: int
    unresolved_incidents: int
    expectancy_lcb_r: Decimal | None = None
    drawdown_fraction: Decimal | None = None
    slippage_model_error: Decimal | None = None
    lab: Mapping[str, Decimal] = field(default_factory=lambda: MappingProxyType({}))
    e_value: Decimal | None = None

    def __post_init__(self) -> None:
        counts = (self.trades, self.span_ns, self.distinct_regimes, self.unresolved_incidents)
        if not all(_is_count(value) for value in counts):
            _refuse(GateRefusal.INPUT)
        numbers = (self.expectancy_lcb_r, self.drawdown_fraction, self.slippage_model_error)
        if not all(_is_optional_number(value) for value in numbers):
            _refuse(GateRefusal.INPUT)
        if not isinstance(self.lab, Mapping):
            _refuse(GateRefusal.INPUT)
        lab = dict(self.lab)
        for name, value in lab.items():
            if name not in REQUIRE_ITEMS or type(value) is not Decimal or not value.is_finite():
                _refuse(GateRefusal.INPUT)
        object.__setattr__(self, "lab", MappingProxyType(lab))
        if not _is_optional_number(self.e_value):
            _refuse(GateRefusal.INPUT)
        if self.e_value is not None and self.e_value < _ZERO:
            _refuse(GateRefusal.NEGATIVE_E)


@dataclass(frozen=True, slots=True)
class GateTiming:
    """When the evaluation happens, when the stage was entered and the last demotion, in ns."""

    now_ns: int
    stage_entered_ns: int
    last_demotion_ns: int | None = None

    def __post_init__(self) -> None:
        if not (_is_count(self.now_ns) and _is_count(self.stage_entered_ns)):
            _refuse(GateRefusal.INPUT)
        if self.stage_entered_ns > self.now_ns:
            _refuse(GateRefusal.INPUT)
        demoted = self.last_demotion_ns
        if demoted is not None and (not _is_count(demoted) or demoted > self.now_ns):
            _refuse(GateRefusal.INPUT)


def _dwell_met(policy: _GatePolicy, timing: GateTiming) -> bool:
    if timing.now_ns - timing.stage_entered_ns < policy.dwell_ns:
        return False
    demoted = timing.last_demotion_ns
    return demoted is None or timing.now_ns - demoted >= policy.cooldown_ns


# --- grading ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GateCriterionRow:
    """One criterion: its outcome, the observed value, the bound it was held to, and a waiver.

    ``min_days`` is recorded in nanoseconds (observed ``span_ns``, bound days times ``DAY_NS``).
    """

    criterion: GateCriterion
    outcome: RowOutcome
    observed: Decimal | None = None
    bound: Decimal | None = None
    waived: bool = False


def _observed(evidence: GateEvidence, criterion: GateCriterion) -> Decimal | None:
    simple: Mapping[GateCriterion, int | Decimal | None] = {
        GateCriterion.MIN_TRADES: evidence.trades,
        GateCriterion.MIN_DAYS: evidence.span_ns,
        GateCriterion.MIN_DISTINCT_REGIMES: evidence.distinct_regimes,
        GateCriterion.MIN_EXPECTANCY_LCB_R: evidence.expectancy_lcb_r,
        GateCriterion.MAX_DRAWDOWN_FRACTION: evidence.drawdown_fraction,
        GateCriterion.MAX_SLIPPAGE_MODEL_ERROR: evidence.slippage_model_error,
        GateCriterion.MAX_UNRESOLVED_INCIDENTS: evidence.unresolved_incidents,
    }
    value = simple[criterion] if criterion in simple else evidence.lab.get(criterion.value)
    return None if value is None else Decimal(value)


def _effective_bound(spec: _Spec, bound: Decimal, min_n_floor: int) -> Decimal:
    """A floor item graded at max(policy, ``min_n_floor``); ``min_days`` is already in ns.

    The floor side is exact integer arithmetic (``Decimal`` of an ``int`` is exact), so no
    exact-context failure can arise here.
    """
    if spec.criterion not in _FLOORS:
        return bound
    if spec.criterion is GateCriterion.MIN_DAYS:
        return max(bound, Decimal(min_n_floor * DAY_NS))
    return max(bound, Decimal(min_n_floor))


def _grade(spec: _Spec, observed: Decimal | None, bound: Decimal) -> GateCriterionRow:
    if observed is None:
        ok = False
    elif spec.at_least:
        ok = observed >= bound
    else:
        ok = observed <= bound
    outcome = RowOutcome.PASSED if ok else RowOutcome.FAILED
    return GateCriterionRow(spec.criterion, outcome, observed, bound)


def _e_value_row(e_value: Decimal | None, alpha: Decimal) -> GateCriterionRow:
    """``e >= 1 / alpha`` as ``e * alpha >= 1``, exact; the bound shown is ``alpha``.

    ``alpha`` was computed exactly when the policy was read; only a product that the exact
    context cannot hold (an e-value with too many digits) is refused here, as INEXACT.
    """
    try:
        ok = e_value is not None and _EXACT.multiply(e_value, alpha) >= _ONE
    except DecimalException:
        _refuse(GateRefusal.INEXACT)
    outcome = RowOutcome.PASSED if ok else RowOutcome.FAILED
    return GateCriterionRow(GateCriterion.E_VALUE_ABSOLUTE, outcome, e_value, alpha)


def _rows(
    gate: Gate, policy: _GatePolicy, evidence: GateEvidence, min_n_floor: int
) -> tuple[GateCriterionRow, ...]:
    rows: list[GateCriterionRow] = []
    for spec, bound in policy.bounds:
        observed = _observed(evidence, spec.criterion)
        if bound is None:
            rows.append(
                GateCriterionRow(spec.criterion, RowOutcome.NOT_APPLIED, observed, waived=True)
            )
            continue
        rows.append(_grade(spec, observed, _effective_bound(spec, bound, min_n_floor)))
    if gate is Gate.PAPER_TO_SHADOW and policy.alpha is not None:
        rows.append(_e_value_row(evidence.e_value, policy.alpha))
    return tuple(rows)


# --- persistence and the evaluation -------------------------------------------------------------


def advance_persistence(count: int, *, passed: bool, counted: bool) -> int:
    """The persistence count after one graded evaluation (8.2).

    A failed evaluation resets it to zero; a passing counted evaluation adds one; a passing
    evaluation that does not count (a refresh, ``promo_pin.counts_toward_persistence``) keeps it.
    """
    if not _is_count(count):
        _refuse(GateRefusal.INPUT)
    if type(passed) is not bool:
        _refuse(GateRefusal.INPUT)
    if type(counted) is not bool:
        _refuse(GateRefusal.INPUT)
    if not passed:
        return 0
    return count + 1 if counted else count


class GateStatus(StrEnum):
    """Whether the gate's absolute criteria are met with enough persistence."""

    PASSED = "PASSED"
    HOLD = "HOLD"


class GateCode(StrEnum):
    """The reason for a gate status. ``DWELL_NOT_MET`` is the GLOSSARY ``PROMO`` code."""

    CRITERIA_PASSED = "CRITERIA_PASSED"
    PERSISTENCE_PENDING = "PERSISTENCE_PENDING"
    CRITERIA_FAILED = "CRITERIA_FAILED"
    DWELL_NOT_MET = "PROMO.DWELL_NOT_MET"


@dataclass(frozen=True, slots=True)
class GateEvaluation:
    """One evaluation of one gate: status, code, graded rows and the new persistence count."""

    gate: Gate
    status: GateStatus
    code: GateCode
    rows: tuple[GateCriterionRow, ...]
    persistence_count: int

    @property
    def failed(self) -> tuple[GateCriterion, ...]:
        """The criteria that failed, in row order."""
        return tuple(row.criterion for row in self.rows if row.outcome is RowOutcome.FAILED)

    @property
    def waived(self) -> tuple[GateCriterion, ...]:
        """The criteria the policy waived with ``NOT_REQUIRED``, in row order."""
        return tuple(row.criterion for row in self.rows if row.waived)


def evaluate_gate(
    gate: Gate,
    values: Mapping[str, object],
    evidence: GateEvidence,
    timing: GateTiming,
    *,
    min_n_floor: int,
    persistence_count: int,
    counted: bool,
) -> GateEvaluation:
    """Grade ``gate`` under the policy ``values`` (refusals promote nothing).

    The policy is read first (``SYS.POLICY_INCOMPLETE``, ``WaiverRefusedError``), then dwell and
    cooldown (HOLD ``PROMO.DWELL_NOT_MET``, count kept), then every criterion, then persistence.
    """
    if type(gate) is not Gate:
        _refuse(GateRefusal.INPUT)
    if not isinstance(values, Mapping):
        _refuse(GateRefusal.INPUT)
    if type(min_n_floor) is not int or min_n_floor < 1:
        _refuse(GateRefusal.INPUT, MIN_N_FLOOR_KEY)
    if type(evidence) is not GateEvidence or type(timing) is not GateTiming:
        _refuse(GateRefusal.INPUT)
    if not _is_count(persistence_count) or type(counted) is not bool:
        _refuse(GateRefusal.INPUT)
    policy = _gate_policy(gate, values)
    if not _dwell_met(policy, timing):
        return GateEvaluation(gate, GateStatus.HOLD, GateCode.DWELL_NOT_MET, (), persistence_count)
    rows = _rows(gate, policy, evidence, min_n_floor)
    passed = all(row.outcome is not RowOutcome.FAILED for row in rows)
    count = advance_persistence(persistence_count, passed=passed, counted=counted)
    if not passed:
        return GateEvaluation(gate, GateStatus.HOLD, GateCode.CRITERIA_FAILED, rows, count)
    if count < policy.persistence_windows:
        return GateEvaluation(gate, GateStatus.HOLD, GateCode.PERSISTENCE_PENDING, rows, count)
    return GateEvaluation(gate, GateStatus.PASSED, GateCode.CRITERIA_PASSED, rows, count)


# --- the starting templates ---------------------------------------------------------------------


def _template() -> dict[str, Decimal | str]:
    table: dict[Gate, tuple[str, ...]] = {
        # min_trades, min_days, min_distinct_regimes, min_expectancy_lcb_R,
        # max_drawdown_fraction, max_slippage_model_error, max_unresolved_incidents (LR 8.3)
        Gate.LAB_TO_PAPER: ("200", "365", "3", "0.0", "0.20", NOT_REQUIRED, "0"),
        Gate.OBSERVE_TO_PAPER: ("30", "7", "1", NOT_REQUIRED, NOT_REQUIRED, NOT_REQUIRED, "0"),
        Gate.PAPER_TO_SHADOW: ("50", "21", "2", "-0.10", "0.15", "0.50", "0"),
        Gate.SHADOW_TO_CONTROLLED_LIVE: ("100", "30", "2", "0.0", "0.12", "0.35", "0"),
        Gate.CONTROLLED_LIVE_TO_FULL_LIVE: ("100", "45", "2", "0.0", "0.10", "0.25", "0"),
    }
    values: dict[str, Decimal | str] = {}
    for gate, row in table.items():
        for spec, text in zip(_GATE_SPECS, row, strict=True):
            values[_gate_key(gate, spec.criterion)] = (
                text if text == NOT_REQUIRED else Decimal(text)
            )
    require = ("0.0", "0.6", "0.5", "0.6", "0.0", "0.30", "0.05", "0.95", "0.20", "0")
    for spec, text in zip(_REQUIRE_SPECS, require, strict=True):
        values[_require_key(spec.criterion)] = Decimal(text)
    values[CI_LEVEL_KEY] = Decimal("0.95")
    values[PERSISTENCE_KEY] = Decimal(3)
    values["promo.eval_interval_s"] = Decimal(86400)
    for stage, seconds in zip(_DWELL_STAGES, (604800, 1209600, 1814400), strict=True):
        values[f"{DWELL_KEY_PREFIX}{stage}"] = Decimal(seconds)
    values[COOLDOWN_KEY] = Decimal(1209600)  # LR 8.5 (LR-27), not a row of the 8.3 table
    return values


TEMPLATE_LR83: Final[Mapping[str, Decimal | str]] = MappingProxyType(_template())
"""The LR 8.3 starting template (plus the LR 8.5 cooldown) as a policy mapping."""

TEMPLATE_PLAN59: Final[Mapping[str, Decimal | str]] = MappingProxyType(
    {
        **_template(),
        _gate_key(Gate.PAPER_TO_SHADOW, GateCriterion.MIN_TRADES): Decimal(100),
        _gate_key(Gate.PAPER_TO_SHADOW, GateCriterion.MIN_DAYS): Decimal(14),
        _gate_key(Gate.PAPER_TO_SHADOW, GateCriterion.MIN_DISTINCT_REGIMES): Decimal(2),
    }
)
"""The template with the plan 5.9 PAPER forward floors (100 trades, 14 days, 2 regimes).

Plan 5.9's LAB to PAPER numbers equal the 8.3 ones and its forward alpha 0.05 equals
``1 - promo.ci_level`` at 0.95; its 2 regimes equal the 8.3 ``paper_to_shadow`` row, so only
``min_trades`` and ``min_days`` of ``paper_to_shadow`` differ.
"""
