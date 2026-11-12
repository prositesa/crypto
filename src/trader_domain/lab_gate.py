"""P12 BT13 LAB_to_PAPER evaluator: one sealed report against explicit promo values (pure L0).

PLAN 4.5 LAB_to_PAPER with C13/C14 and the BT13 ``promo.lab.*`` keys. The verdict is a
hypothetical-evidence judgement only: it activates nothing, grants no permission to trade
and proves neither the report's producer nor its data. Every threshold arrives as an explicit
typed argument; this module reads no Settings, clock, file or entropy and holds no default.

Rules of the evaluator:

* Cost-sensitive clauses read the ``stress.*`` metrics only (Q10); ``base.*`` twins and any
  other report metric are display data and are ignored.
* A missing policy value (a ``None`` promo field or user drawdown limit) is the refusal
  ``SYS.POLICY_INCOMPLETE``; no default replaces it.
* C13: the Monte Carlo drawdown bound is min(promo.lab.mc_dd_p95_max, the user's
  risk.limits.max_drawdown_fraction); it tightens only.
* Evidence must be one BACKTEST report of one model-version set with no HYPOTHETICAL-only
  (shadow) rows pooled in (S8, LR-18); a FORWARD_ONLY report belongs to the forward route.
* A missing or null metric and a thin sample are INSUFFICIENT_DATA, never FAIL and never PASS.

Verdict precedence: any REFUSED finding gives FAIL; otherwise any INSUFFICIENT finding gives
INSUFFICIENT_DATA; otherwise any FAILED finding gives FAIL; no finding gives PASS. The crash
suite and its ``promo.lab.crash_days_hash`` are not judged here (a hash is not a metric value).
Comparisons are exact Decimal comparisons under LEARN_CTX; no value is rounded or derived.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from typing import Annotated, Final, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.lab_records import ReportRecord
from trader_domain.lab_vocab import INT64_MAX, LabLabel, LabModel, RawDecimal, Ref
from trader_domain.learn_stats import LEARN_CTX, native_decimal
from trader_domain.risk_intent import RiskBook


class LabGateVerdict(StrEnum):
    PASS = "PASS"  # noqa: S105  a verdict word, not a credential
    FAIL = "FAIL"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class LabGateOutcome(StrEnum):
    """Why one finding blocks PASS; the verdict follows the precedence in the module text."""

    REFUSED = "REFUSED"
    INSUFFICIENT = "INSUFFICIENT"
    FAILED = "FAILED"


class LabGateMetric(StrEnum):
    """The closed table of report metric names this gate consumes."""

    HYPOTHETICAL_ONLY_ROWS = "evidence.hypothetical_only_rows"
    MODEL_VERSION_SETS = "evidence.model_version_sets"
    LEAKAGE_FLAGS = "integrity.leakage_flags"
    LOCKED_TEST_PASSED = "integrity.locked_test_passed"
    N_EFF = "sample.n_eff"
    DAYS = "sample.days"
    REGIMES = "sample.regimes"
    SYMBOLS = "sample.symbols"
    SMALL_FAMILY = "sample.small_family"
    OOS_LCB_R_1X = "stress.oos_lcb_r_1x"
    OOS_LCB_R_2X = "stress.oos_lcb_r_2x"
    WF_POSITIVE_FRACTION = "stress.wf_positive_fraction"
    WF_DEGRADATION = "stress.wf_degradation"
    PARAM_STABILITY = "stress.param_stability"
    DSR_FAMILY = "stress.dsr_family"
    DSR_GLOBAL = "stress.dsr_global"
    PBO = "stress.pbo"
    MC_DD_P95 = "stress.mc_dd_p95_fraction"
    MC_P_MEAN_LE0 = "stress.mc_p_mean_le0"
    BASELINE_P = "stress.baseline_p"
    CONCENTRATION_SYMBOL = "stress.concentration_symbol"
    CONCENTRATION_DAY = "stress.concentration_day"
    CONCENTRATION_REGIME = "stress.concentration_regime"
    YEAR_POSITIVE_FRACTION = "stress.year_positive_fraction"
    GROSS_OVER_COST = "stress.gross_over_cost"


class LabGateReason(StrEnum):
    POLICY_INCOMPLETE = "SYS.POLICY_INCOMPLETE"
    EVIDENCE_NOT_BACKTEST = "LAB.EVIDENCE_NOT_BACKTEST"
    FORWARD_ONLY_ROUTE = "LAB.FORWARD_ONLY_ROUTE"
    METRIC_MISSING = "LAB.METRIC_MISSING"
    METRIC_MALFORMED = "LAB.METRIC_MALFORMED"
    HYPOTHETICAL_POOLED = "LAB.HYPOTHETICAL_POOLED"
    MODEL_VERSIONS_POOLED = "LAB.MODEL_VERSIONS_POOLED"
    LEAKAGE_FLAGGED = "LAB.LEAKAGE_FLAGGED"
    LOCKED_TEST_NOT_PASSED = "LAB.LOCKED_TEST_NOT_PASSED"
    TRADES_BELOW_MIN = "LAB.TRADES_BELOW_MIN"
    N_EFF_BELOW_MIN = "LAB.N_EFF_BELOW_MIN"
    DAYS_BELOW_MIN = "LAB.DAYS_BELOW_MIN"
    REGIMES_BELOW_MIN = "LAB.REGIMES_BELOW_MIN"
    SYMBOLS_BELOW_MIN = "LAB.SYMBOLS_BELOW_MIN"
    OOS_LCB_1X_BELOW_MIN = "LAB.OOS_LCB_1X_BELOW_MIN"
    OOS_LCB_2X_BELOW_MIN = "LAB.OOS_LCB_2X_BELOW_MIN"
    WF_POSITIVE_FRACTION_LOW = "LAB.WF_POSITIVE_FRACTION_LOW"
    WF_DEGRADED = "LAB.WF_DEGRADED"
    PARAM_UNSTABLE = "LAB.PARAM_UNSTABLE"
    DSR_FAMILY_LOW = "LAB.DSR_FAMILY_LOW"
    DSR_GLOBAL_LOW = "LAB.DSR_GLOBAL_LOW"
    PBO_HIGH = "LAB.PBO_HIGH"
    MC_DRAWDOWN_HIGH = "LAB.MC_DRAWDOWN_HIGH"
    MC_NONPOSITIVE_MEAN = "LAB.MC_NONPOSITIVE_MEAN"
    BASELINE_NOT_BEATEN = "LAB.BASELINE_NOT_BEATEN"
    CONCENTRATED_SYMBOL = "LAB.CONCENTRATED_SYMBOL"
    CONCENTRATED_DAY = "LAB.CONCENTRATED_DAY"
    CONCENTRATED_REGIME = "LAB.CONCENTRATED_REGIME"
    YEARS_NOT_POSITIVE = "LAB.YEARS_NOT_POSITIVE"
    COST_MARGIN_THIN = "LAB.COST_MARGIN_THIN"


_Count = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
_UnitFraction = Annotated[RawDecimal, Field(ge=0, le=1)]


class LabPromoValues(LabModel):
    """The ``promo.lab.*`` values of one evaluation; ``None`` states a missing key, no default."""

    min_trades: _Count | None
    min_n_eff: _Count | None
    min_days: _Count | None
    min_regimes: _Count | None
    min_symbols: _Count | None
    min_symbols_small_family: _Count | None
    oos_lcb_min_r: RawDecimal | None
    wf_positive_fraction: _UnitFraction | None
    wf_degradation: _UnitFraction | None
    param_stability: _UnitFraction | None
    dsr_family: _UnitFraction | None
    dsr_global: _UnitFraction | None
    pbo_max: _UnitFraction | None
    mc_dd_p95_max: _UnitFraction | None
    mc_p_mean_le0_max: _UnitFraction | None
    baseline_p_max: _UnitFraction | None
    concentration_symbol: _UnitFraction | None
    concentration_day: _UnitFraction | None
    concentration_regime: _UnitFraction | None
    year_positive_fraction: _UnitFraction | None
    gross_over_stress_cost_min: Annotated[RawDecimal, Field(ge=0)] | None


class LabGateLimits(LabModel):
    """The user's own drawdown limit (risk.limits.max_drawdown_fraction), read by the caller."""

    max_drawdown_fraction: Annotated[RawDecimal, Field(gt=0, le=1)] | None


class LabGateFinding(LabModel):
    reason: LabGateReason
    subject: Ref
    outcome: LabGateOutcome


TRADE_COUNT: Final = "record.trade_count"
USER_DRAWDOWN_KEY: Final = "risk.limits.max_drawdown_fraction"
_PROMO_PREFIX: Final = "promo.lab."
_KEY_SPELLING: Final = {"oos_lcb_min_r": "oos_lcb_min_R"}
_SYMBOLS_FIELD: Final = "min_symbols"
_SMALL_FAMILY_FIELD: Final = "min_symbols_small_family"
_DRAWDOWN_FIELD: Final = "mc_dd_p95_max"
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)


def policy_key(field: str) -> str:
    """The registered key name of one LabPromoValues field."""
    return _PROMO_PREFIX + _KEY_SPELLING.get(field, field)


def _verdict(findings: tuple[LabGateFinding, ...]) -> LabGateVerdict:
    outcomes = tuple(finding.outcome for finding in findings)
    if LabGateOutcome.REFUSED in outcomes:
        return LabGateVerdict.FAIL
    if LabGateOutcome.INSUFFICIENT in outcomes:
        return LabGateVerdict.INSUFFICIENT_DATA
    if LabGateOutcome.FAILED in outcomes:
        return LabGateVerdict.FAIL
    return LabGateVerdict.PASS


def _reasons(findings: tuple[LabGateFinding, ...]) -> tuple[LabGateReason, ...]:
    return tuple(dict.fromkeys(finding.reason for finding in findings))


class LabGateResult(LabModel):
    """Verdict, reason codes in clause order (each once) and the findings they come from."""

    verdict: LabGateVerdict
    reasons: tuple[LabGateReason, ...]
    findings: tuple[LabGateFinding, ...]
    drawdown_bound: RawDecimal | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.verdict is not _verdict(self.findings) or self.reasons != _reasons(self.findings):
            raise ValueError("gate verdict and reasons are exactly those of its findings")
        return self


class _Op(StrEnum):
    AT_LEAST = "AT_LEAST"
    AT_MOST = "AT_MOST"
    EQUAL = "EQUAL"


class _Domain(StrEnum):
    ANY = "ANY"
    NONNEGATIVE = "NONNEGATIVE"
    UNIT = "UNIT"


@dataclass(frozen=True, slots=True)
class _Clause:
    subject: str
    op: _Op
    bound: Decimal | str
    """A fixed value, or the LabPromoValues field that supplies it."""
    reason: LabGateReason
    outcome: LabGateOutcome
    domain: _Domain


_M = LabGateMetric
_R = LabGateReason
_O = LabGateOutcome
_D = _Domain

CLAUSES: Final[tuple[_Clause, ...]] = (
    _Clause(
        _M.HYPOTHETICAL_ONLY_ROWS,
        _Op.EQUAL,
        _ZERO,
        _R.HYPOTHETICAL_POOLED,
        _O.REFUSED,
        _D.NONNEGATIVE,
    ),
    _Clause(
        _M.MODEL_VERSION_SETS, _Op.EQUAL, _ONE, _R.MODEL_VERSIONS_POOLED, _O.REFUSED, _D.NONNEGATIVE
    ),
    _Clause(_M.LEAKAGE_FLAGS, _Op.EQUAL, _ZERO, _R.LEAKAGE_FLAGGED, _O.REFUSED, _D.NONNEGATIVE),
    _Clause(
        _M.LOCKED_TEST_PASSED,
        _Op.EQUAL,
        _ONE,
        _R.LOCKED_TEST_NOT_PASSED,
        _O.REFUSED,
        _D.NONNEGATIVE,
    ),
    _Clause(
        TRADE_COUNT,
        _Op.AT_LEAST,
        "min_trades",
        _R.TRADES_BELOW_MIN,
        _O.INSUFFICIENT,
        _D.NONNEGATIVE,
    ),
    _Clause(
        _M.N_EFF, _Op.AT_LEAST, "min_n_eff", _R.N_EFF_BELOW_MIN, _O.INSUFFICIENT, _D.NONNEGATIVE
    ),
    _Clause(_M.DAYS, _Op.AT_LEAST, "min_days", _R.DAYS_BELOW_MIN, _O.INSUFFICIENT, _D.NONNEGATIVE),
    _Clause(
        _M.REGIMES,
        _Op.AT_LEAST,
        "min_regimes",
        _R.REGIMES_BELOW_MIN,
        _O.INSUFFICIENT,
        _D.NONNEGATIVE,
    ),
    _Clause(
        _M.SYMBOLS,
        _Op.AT_LEAST,
        _SYMBOLS_FIELD,
        _R.SYMBOLS_BELOW_MIN,
        _O.INSUFFICIENT,
        _D.NONNEGATIVE,
    ),
    _Clause(
        _M.OOS_LCB_R_1X, _Op.AT_LEAST, "oos_lcb_min_r", _R.OOS_LCB_1X_BELOW_MIN, _O.FAILED, _D.ANY
    ),
    _Clause(
        _M.OOS_LCB_R_2X, _Op.AT_LEAST, "oos_lcb_min_r", _R.OOS_LCB_2X_BELOW_MIN, _O.FAILED, _D.ANY
    ),
    _Clause(
        _M.WF_POSITIVE_FRACTION,
        _Op.AT_LEAST,
        "wf_positive_fraction",
        _R.WF_POSITIVE_FRACTION_LOW,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(_M.WF_DEGRADATION, _Op.AT_LEAST, "wf_degradation", _R.WF_DEGRADED, _O.FAILED, _D.ANY),
    _Clause(
        _M.PARAM_STABILITY, _Op.AT_LEAST, "param_stability", _R.PARAM_UNSTABLE, _O.FAILED, _D.UNIT
    ),
    _Clause(_M.DSR_FAMILY, _Op.AT_LEAST, "dsr_family", _R.DSR_FAMILY_LOW, _O.FAILED, _D.UNIT),
    _Clause(_M.DSR_GLOBAL, _Op.AT_LEAST, "dsr_global", _R.DSR_GLOBAL_LOW, _O.FAILED, _D.UNIT),
    _Clause(_M.PBO, _Op.AT_MOST, "pbo_max", _R.PBO_HIGH, _O.FAILED, _D.UNIT),
    _Clause(
        _M.MC_DD_P95, _Op.AT_MOST, _DRAWDOWN_FIELD, _R.MC_DRAWDOWN_HIGH, _O.FAILED, _D.NONNEGATIVE
    ),
    _Clause(
        _M.MC_P_MEAN_LE0,
        _Op.AT_MOST,
        "mc_p_mean_le0_max",
        _R.MC_NONPOSITIVE_MEAN,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(
        _M.BASELINE_P, _Op.AT_MOST, "baseline_p_max", _R.BASELINE_NOT_BEATEN, _O.FAILED, _D.UNIT
    ),
    _Clause(
        _M.CONCENTRATION_SYMBOL,
        _Op.AT_MOST,
        "concentration_symbol",
        _R.CONCENTRATED_SYMBOL,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(
        _M.CONCENTRATION_DAY,
        _Op.AT_MOST,
        "concentration_day",
        _R.CONCENTRATED_DAY,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(
        _M.CONCENTRATION_REGIME,
        _Op.AT_MOST,
        "concentration_regime",
        _R.CONCENTRATED_REGIME,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(
        _M.YEAR_POSITIVE_FRACTION,
        _Op.AT_LEAST,
        "year_positive_fraction",
        _R.YEARS_NOT_POSITIVE,
        _O.FAILED,
        _D.UNIT,
    ),
    _Clause(
        _M.GROSS_OVER_COST,
        _Op.AT_LEAST,
        "gross_over_stress_cost_min",
        _R.COST_MARGIN_THIN,
        _O.FAILED,
        _D.ANY,
    ),
)
"""Judged in this order; the reason order of a result is this order after the refusals."""


def _finding(reason: LabGateReason, subject: str, outcome: LabGateOutcome) -> LabGateFinding:
    return LabGateFinding(reason=reason, subject=subject, outcome=outcome)


def _observed(report: ReportRecord) -> dict[str, Decimal | None]:
    known = frozenset(metric.value for metric in LabGateMetric)
    observed: dict[str, Decimal | None] = {
        metric.name: None if metric.value is None else native_decimal(metric.value)
        for metric in report.metrics
        if metric.name in known
    }
    observed[TRADE_COUNT] = Decimal(report.trade_count)
    return observed


def _context_findings(report: ReportRecord) -> Iterator[LabGateFinding]:
    if report.context.book is not RiskBook.BACKTEST:
        yield _finding(_R.EVIDENCE_NOT_BACKTEST, "context.book", _O.REFUSED)
    if LabLabel.FORWARD_ONLY in report.context.labels:
        yield _finding(_R.FORWARD_ONLY_ROUTE, "context.labels", _O.REFUSED)


def _policy_findings(promo: LabPromoValues, limits: LabGateLimits) -> Iterator[LabGateFinding]:
    for field in LabPromoValues.model_fields:
        if getattr(promo, field) is None:
            yield _finding(_R.POLICY_INCOMPLETE, policy_key(field), _O.REFUSED)
    if limits.max_drawdown_fraction is None:
        yield _finding(_R.POLICY_INCOMPLETE, USER_DRAWDOWN_KEY, _O.REFUSED)


def _family_findings(observed: dict[str, Decimal | None]) -> Iterator[LabGateFinding]:
    small = observed.get(_M.SMALL_FAMILY)
    if small is None:
        yield _finding(_R.METRIC_MISSING, _M.SMALL_FAMILY, _O.INSUFFICIENT)
    elif small not in {_ZERO, _ONE}:
        yield _finding(_R.METRIC_MALFORMED, _M.SMALL_FAMILY, _O.REFUSED)


def _policy_value(promo: LabPromoValues, field: str) -> Decimal | None:
    value: int | Decimal | None = getattr(promo, field)
    return None if value is None else native_decimal(Decimal(value))


def _bound(
    clause: _Clause,
    observed: dict[str, Decimal | None],
    promo: LabPromoValues,
    limits: LabGateLimits,
) -> Decimal | None:
    """The clause's threshold, or None when its policy or family fact is already reported."""
    if isinstance(clause.bound, Decimal):
        return clause.bound
    field = clause.bound
    if field == _SYMBOLS_FIELD:
        small = observed.get(_M.SMALL_FAMILY)
        if small not in {_ZERO, _ONE}:
            return None
        if small == _ONE:
            field = _SMALL_FAMILY_FIELD
    value = _policy_value(promo, field)
    if value is None or field != _DRAWDOWN_FIELD:
        return value
    limit = limits.max_drawdown_fraction
    return None if limit is None else min(value, limit)


def _in_domain(domain: _Domain, value: Decimal) -> bool:
    if domain is _Domain.UNIT:
        return _ZERO <= value <= _ONE
    return domain is _Domain.ANY or value >= _ZERO


def _holds(op: _Op, value: Decimal, bound: Decimal) -> bool:
    if op is _Op.AT_LEAST:
        return value >= bound
    if op is _Op.AT_MOST:
        return value <= bound
    return value == bound


def _clause_findings(
    clause: _Clause, value: Decimal | None, bound: Decimal | None
) -> Iterator[LabGateFinding]:
    if value is None:
        yield _finding(_R.METRIC_MISSING, clause.subject, _O.INSUFFICIENT)
    elif not _in_domain(clause.domain, value):
        yield _finding(_R.METRIC_MALFORMED, clause.subject, _O.REFUSED)
    elif bound is not None and not _holds(clause.op, value, bound):
        yield _finding(clause.reason, clause.subject, clause.outcome)


def evaluate(report: ReportRecord, promo: LabPromoValues, limits: LabGateLimits) -> LabGateResult:
    """Judge one sealed report; the result is evidence for a proposal, never an activation."""
    for model, value in ((ReportRecord, report), (LabPromoValues, promo), (LabGateLimits, limits)):
        if type(value) is not model:
            raise TypeError("the gate takes its exact typed report, promo values and limits")
        model.model_validate(value)
    with localcontext(LEARN_CTX):
        observed = _observed(report)
        found = [
            *_context_findings(report),
            *_policy_findings(promo, limits),
            *_family_findings(observed),
        ]
        drawdown_bound: Decimal | None = None
        for clause in CLAUSES:
            bound = _bound(clause, observed, promo, limits)
            if clause.bound == _DRAWDOWN_FIELD:
                drawdown_bound = bound
            found.extend(_clause_findings(clause, observed.get(clause.subject), bound))
    findings = tuple(found)
    return LabGateResult(
        verdict=_verdict(findings),
        reasons=_reasons(findings),
        findings=findings,
        drawdown_bound=drawdown_bound,
    )
