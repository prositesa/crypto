"""P12 BT13 L0 report metrics and the ReportRecord builder whose result ``lab_gate`` judges.

PLAN 4.5 ("Regime reports", "LAB_to_PAPER"), BT13 Behaviour (reports show gross, costs and net
side by side, cost per trade in R, the liquidity-tercile split, results with and without the top
symbol and trades needed n = (1.645 sd / mean)^2) and BT13 Mutations; IP12-10 and IP12-11. The
record ``build_report`` returns goes straight into ``lab_gate.evaluate``: the gate metrics carry
exactly the ``LabGateMetric`` names, the names are sorted, and a missing value stays None.

Input: one ``EpisodeOutcome`` per LP 5.2 episode, the unit of analysis: its instrument, contract
family, entry time (whose UTC day and calendar year group it), the supplied point-in-time
regime_v0 bucket (never relabelled here), liquidity tercile, P4 correlation cluster, gross R,
STRESS cost R, STRESS net R (exactly gross minus STRESS cost), BASE net R, the HYPOTHETICAL-only
flag (a shadow row, S8 and LR-18) and its model-version digest. Every R value is caller DATA.

Computed here, on STRESS net R unless named otherwise, rows in time order (ties by reference):

* ``sample.n_eff``: Kish of unit episode weights / ``learn_stats.design_effect`` over the
  clusters / ``learn_stats.hac_factor`` with the caller's explicit lags; None stays None.
* ``sample.days`` (whole UTC days of the supplied evaluated window), ``sample.regimes``
  (regime_v0 buckets with n_eff >= 30), ``sample.symbols`` (distinct instruments) and
  the STRESS negative-regime-cell count.
* ``stress.concentration_symbol``, ``_day`` and ``_regime``: the largest group's share of the
  total POSITIVE contribution; None when no group total is positive.
* ``stress.year_positive_fraction``: positive calendar years over the years with n_eff >= 30.
* ``stress.gross_over_cost``: mean gross R over mean STRESS cost R; None unless the cost is > 0.
* ``evidence.hypothetical_only_rows`` and ``evidence.model_version_sets``.
* ``base.*`` twins of the four net metrics, and ``display.*`` rows: gross, costs and net side by
  side (totals and per trade), the mean, trades needed, the result without the top symbol, the
  liquidity-tercile split and the regime cells (n_eff, mean, UCB90 and the flag "n_eff >= 50 and
  UCB90 < 0"). The gate reads the separate STRESS negative-cell metric.

Taken as given (``ExternalMetrics``: a value or None, never a default): the WF, parameter
stability, DSR, PBO, Monte Carlo, baseline, OOS LCB, leakage and locked-test values.

Arithmetic: exact ``Fraction`` totals; n_eff, UCB90 and moments come from the learn_stats and
lab_stats kernels under LEARN_CTX. A gate share is a multiple of 1e-12 rounded AWAY from a pass:
concentration up (an AT_MOST clause), the year fraction and gross over cost down (AT_LEAST
clauses). Display values round half-even.

Design readings (recorded; no threshold is set here): LEARNING_RESEARCH rows 150-151 name the
walk-forward and stability evidence ``wf_positive_window_fraction``, ``wf_degradation_ratio`` and
``param_stability_ratio``; they arrive computed upstream as ``stress.wf_positive_fraction``,
``stress.wf_degradation`` and ``stress.param_stability``. Row 239 (``promo.gate.lab_to_paper.
require``) is the template the PLAN BT13 ``promo.lab.*`` keys refine. LR-A9 reads
``wf_degradation_ratio`` as the minimum retained out-of-sample fraction (a lower-bound item), the
direction of the gate's AT_LEAST clause; the value passes through unchanged, never inverted.

Design readings: positive contribution nets losses within each group before taking positive
GROUP totals; trades needed counts episodes, the unit of analysis; the context's model versions
count as one set, so other model versions are pooled evidence. Reports admit only the current
crypto perpetual family on the four supported linear venue segments; retired small-family
symbol-count exceptions are absent. Negative regime cells are gate evidence, not display only.

Pure L0: no I/O, clock, float, entropy, ``hash()`` or ``id()``. The record is hypothetical
evidence for a proposal: it activates nothing and authenticates neither its producer nor its data.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Self

from pydantic import StrictBool, model_validator

from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_table import Tercile
from trader_domain.lab_gate import LabGateMetric
from trader_domain.lab_records import ReportMetric, ReportRecord
from trader_domain.lab_spec import JobSpec, TimeWindow
from trader_domain.lab_stats import MAX_SERIES, CandidateBlocks, grouped_returns, raw_moments
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, RecordDecimal, Ref
from trader_domain.learn_stats import (
    LEARN_CTX,
    bounds,
    design_effect,
    hac_factor,
    n_eff,
    native_decimal,
)
from trader_domain.risk_records import Sha256Hex
from trader_domain.venues import InstrumentKey

MIN_CELL_N_EFF: Final = Decimal(30)
"""PLAN 4.5: a regime bucket and a calendar year count only with n_eff >= 30."""
FLAG_CELL_N_EFF: Final = Decimal(50)
"""PLAN 4.5: a regime bucket with n_eff >= 50 and UCB90 < 0 is flagged."""
TRADES_NEEDED_Z: Final = Decimal("1.645")
"""PLAN BT13: trades needed n = (1.645 sd / mean)^2."""
MAX_EPISODES: Final = MAX_SERIES
"""The lab_stats series bound, reused: every kernel here runs on at most this many episodes."""
STRESS_PREFIX: Final = "stress."
BASE_PREFIX: Final = "base."
DISPLAY_PREFIX: Final = "display."
REPORT_SEGMENTS: Final = (
    ContractVenue.USD_M,
    ContractVenue.BYBIT_LINEAR,
    ContractVenue.OKX_SWAP,
    ContractVenue.KRAKEN_PF,
)
"""Supported linear perpetual venue segments; contract currency is metadata, not a name guess."""

_DAY_NS: Final = 86_400_000_000_000
_UNIX_ORDINAL: Final = date(1970, 1, 1).toordinal()
_SCALE: Final = 10**12
"""1 / learn_stats.OUTPUT_QUANTUM: every derived share here is a multiple of 1e-12."""
_EXPONENT: Final = -12
_UNIT: Final = Decimal(1)

type _Pair = tuple[str, Decimal | None]


class ReportInputCode(StrEnum):
    """Closed refusal codes of the report builder."""

    TOO_MANY_EPISODES = "TOO_MANY_EPISODES"
    DUPLICATE_EPISODE = "DUPLICATE_EPISODE"
    WINDOW_OUTSIDE_EXPERIMENT = "WINDOW_OUTSIDE_EXPERIMENT"
    ENTRY_OUTSIDE_WINDOW = "ENTRY_OUTSIDE_WINDOW"
    TRADES_BELOW_EPISODES = "TRADES_BELOW_EPISODES"


class ReportInputError(ValueError):
    """A typed refusal of malformed report input; nothing is built."""

    def __init__(self, code: ReportInputCode, detail: str) -> None:
        super().__init__(f"{code.value}: {detail}")
        self.code = code


def _utc_date(at_ns: int) -> date:
    return date.fromordinal(_UNIX_ORDINAL + at_ns // _DAY_NS)


class EpisodeOutcome(LabModel):
    """One LP 5.2 episode's realised result in R; its labels are supplied point-in-time DATA."""

    episode_ref: Ref
    key: InstrumentKey
    family: ContractFamily
    entry_ns: Nanoseconds
    regime: RegimeBucket
    liquidity_tercile: Tercile
    cluster_ref: Ref
    gross_r: RawDecimal
    stress_cost_r: RawDecimal
    stress_net_r: RawDecimal
    base_net_r: RawDecimal
    hypothetical_only: StrictBool
    model_versions_sha256: Sha256Hex

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if self.family is not ContractFamily.CRYPTO_PERPETUAL:
            raise ValueError("an episode is a supported crypto perpetual")
        if self.key.segment not in REPORT_SEGMENTS:
            raise ValueError("an episode uses a supported linear perpetual venue segment")
        if Fraction(self.stress_net_r) != Fraction(self.gross_r) - Fraction(self.stress_cost_r):
            raise ValueError("STRESS net R is gross R minus STRESS cost R, exactly")
        return self

    @property
    def utc_day(self) -> str:
        """The UTC day of the entry, ``YYYY-MM-DD``."""
        return _utc_date(self.entry_ns).isoformat()

    @property
    def utc_year(self) -> int:
        """The UTC calendar year of the entry."""
        return _utc_date(self.entry_ns).year


class RegisteredZeroRegimes(LabModel):
    """Core-extracted m_regime=0 facts bound to the registered parameter content hash.

    This is input evidence, not a parameter parser or proof that core extracted it correctly.
    The P10 parameter owner supplies that extraction; an arbitrary gate setting is not an
    acceptable producer. Absence gives no exception. No multiplier is inferred from results.
    """

    parameters_sha256: Sha256Hex
    buckets: tuple[RegimeBucket, ...]

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        expected = tuple(bucket for bucket in RegimeBucket if bucket in self.buckets)
        if expected != self.buckets:
            raise ValueError("zero-regime buckets occur once in catalogue order")
        return self

    def require_job(self, job: JobSpec) -> None:
        if self.parameters_sha256 != job.parameters_sha256:
            raise ValueError("zero regimes must come from the exact registered parameters")


class ExternalMetrics(LabModel):
    """Gate values computed outside this module; each is a value or None, never a default."""

    oos_lcb_r_1x: RecordDecimal | None
    oos_lcb_r_2x: RecordDecimal | None
    wf_positive_fraction: RecordDecimal | None
    wf_degradation: RecordDecimal | None
    param_stability: RecordDecimal | None
    dsr_family: RecordDecimal | None
    dsr_global: RecordDecimal | None
    pbo: RecordDecimal | None
    mc_dd_p95_fraction: RecordDecimal | None
    mc_p_mean_le0: RecordDecimal | None
    baseline_p: RecordDecimal | None
    leakage_flags: RecordDecimal | None
    locked_test_passed: RecordDecimal | None


EXTERNAL_METRICS: Final[MappingProxyType[str, LabGateMetric]] = MappingProxyType(
    {
        "oos_lcb_r_1x": LabGateMetric.OOS_LCB_R_1X,
        "oos_lcb_r_2x": LabGateMetric.OOS_LCB_R_2X,
        "wf_positive_fraction": LabGateMetric.WF_POSITIVE_FRACTION,
        "wf_degradation": LabGateMetric.WF_DEGRADATION,
        "param_stability": LabGateMetric.PARAM_STABILITY,
        "dsr_family": LabGateMetric.DSR_FAMILY,
        "dsr_global": LabGateMetric.DSR_GLOBAL,
        "pbo": LabGateMetric.PBO,
        "mc_dd_p95_fraction": LabGateMetric.MC_DD_P95,
        "mc_p_mean_le0": LabGateMetric.MC_P_MEAN_LE0,
        "baseline_p": LabGateMetric.BASELINE_P,
        "leakage_flags": LabGateMetric.LEAKAGE_FLAGS,
        "locked_test_passed": LabGateMetric.LOCKED_TEST_PASSED,
    }
)
"""Each ``ExternalMetrics`` field and the gate metric it is reported under."""


# --------------------------------------------------------------------------- exact arithmetic


def _total(values: Sequence[Decimal]) -> Fraction:
    return sum((Fraction(native_decimal(value)) for value in values), Fraction())


def _quantum(value: Fraction, rounding: str) -> Decimal:
    """``value`` as an exact multiple of 1e-12, rounded as named (no Decimal context involved)."""
    scaled = value * _SCALE
    if rounding == ROUND_CEILING:
        units = -(-scaled.numerator // scaled.denominator)
    elif rounding == ROUND_FLOOR:
        units = scaled.numerator // scaled.denominator
    elif rounding == ROUND_HALF_EVEN:
        units, remainder = divmod(scaled.numerator, scaled.denominator)
        twice = 2 * remainder
        if twice > scaled.denominator or (twice == scaled.denominator and units % 2):
            units += 1
    else:
        raise ValueError("rounding is ceiling, floor or half-even")
    return Decimal(f"{units}E{_EXPONENT}")


def _display(value: Fraction) -> Decimal:
    return _quantum(value, ROUND_HALF_EVEN)


def _mean(values: Sequence[Decimal]) -> Decimal | None:
    return _display(_total(values) / len(values)) if values else None


# --------------------------------------------------------------------------- metric kernels


def sample_n_eff(
    values: Sequence[Decimal], clusters: Sequence[str], *, hac_lags: int | None
) -> Decimal | None:
    """n_eff of unit-weight episodes in time order: Kish / DEFF / HAC (learn_stats, PLAN 4.5).

    ``hac_lags`` is explicit; None leaves the HAC factor, and so n_eff, unknown. One cluster or
    fewer than two episodes leave the design effect unknown.
    """
    deff = design_effect(values, clusters)
    hac = hac_factor(values, lags=hac_lags)
    return n_eff((_UNIT,) * len(values), deff=deff, hac=hac)


def concentration_share(values: Sequence[Decimal], groups: tuple[str, ...]) -> Decimal | None:
    """The largest group's share of the total POSITIVE contribution (PLAN 4.5 CONCENTRATED).

    Group totals come from ``lab_stats.grouped_returns`` (exact, losses retained). Only positive
    group totals form the denominator, so a loss elsewhere never inflates the share. None when no
    group total is positive. Rounded UP to 1e-12: the share never rounds under a cap.
    """
    totals = grouped_returns(values, groups)
    positive = tuple(total for _, total in totals if total > 0)
    if not positive:
        return None
    denominator = sum(positive, Fraction())
    return _quantum(max(positive) / denominator, ROUND_CEILING)


def _year_positions(years: tuple[int, ...]) -> tuple[tuple[int, ...], ...]:
    """The positions of each calendar year, years ascending, time order kept inside a year."""
    return tuple(
        tuple(index for index, item in enumerate(years) if item == year)
        for year in sorted(set(years))
    )


def year_positive_share(
    values: Sequence[Decimal],
    years: tuple[int, ...],
    clusters: tuple[str, ...],
    *,
    hac_lags: int | None,
) -> Decimal | None:
    """Positive calendar years over the years with n_eff >= 30 (PLAN 4.5); values in time order.

    A year is positive when its total is above zero. None when no year has n_eff >= 30. Rounded
    DOWN to 1e-12: the fraction never rounds over a floor.
    """
    if not len(values) == len(years) == len(clusters):
        raise ValueError("every value has exactly one year and one cluster")
    eligible = positive = 0
    for positions in _year_positions(years):
        year_values = tuple(values[index] for index in positions)
        year_clusters = tuple(clusters[index] for index in positions)
        year_n_eff = sample_n_eff(year_values, year_clusters, hac_lags=hac_lags)
        counted = year_n_eff is not None and year_n_eff >= MIN_CELL_N_EFF
        if counted:
            eligible += 1
            if _total(year_values) > 0:
                positive += 1
    return None if eligible == 0 else _quantum(Fraction(positive, eligible), ROUND_FLOOR)


def gross_over_cost_ratio(gross: Sequence[Decimal], cost: Sequence[Decimal]) -> Decimal | None:
    """Mean gross R over mean STRESS cost R; None unless the cost is positive; rounded DOWN."""
    if len(gross) != len(cost):
        raise ValueError("gross and cost R come in pairs")
    total_cost = _total(cost)
    if total_cost <= 0:
        return None
    return _quantum(_total(gross) / total_cost, ROUND_FLOOR)


def trades_needed(values: Sequence[Decimal]) -> Decimal | None:
    """n = (1.645 sd / mean)^2 episodes, rounded up (PLAN BT13); None without a positive mean."""
    moments = raw_moments(values)
    if moments is None or moments.mean <= 0:
        return None
    z = Fraction(TRADES_NEEDED_Z)
    mean = Fraction(moments.mean)
    needed = z * z * Fraction(moments.sample_variance) / (mean * mean)
    return Decimal(-(-needed.numerator // needed.denominator))


@dataclass(frozen=True, slots=True)
class RegimeCell:
    """One regime_v0 bucket of STRESS net R (PLAN 4.5 regime reports)."""

    bucket: RegimeBucket
    episodes: int
    effective_n: Decimal | None
    mean_r: Decimal | None
    ucb90: Decimal | None
    negative: bool | None

    @property
    def counted(self) -> bool:
        """True when the bucket counts toward ``sample.regimes`` (n_eff >= 30)."""
        return self.effective_n is not None and self.effective_n >= MIN_CELL_N_EFF


def regime_cell(
    bucket: RegimeBucket,
    values: Sequence[Decimal],
    clusters: Sequence[str],
    *,
    hac_lags: int | None,
) -> RegimeCell:
    """n_eff, mean, UCB90 = mean + Z90 sd / sqrt(n_eff) and the flag n_eff >= 50 and UCB90 < 0."""
    effective = sample_n_eff(values, clusters, hac_lags=hac_lags)
    moments = raw_moments(values)
    ucb: Decimal | None = None
    if effective is not None and effective > 0 and moments is not None:
        with localcontext(LEARN_CTX):
            error = (moments.sample_variance / effective).sqrt()
        ucb = bounds(moments.mean, error).upper
    negative = (
        None if effective is None or ucb is None else bool(effective >= FLAG_CELL_N_EFF and ucb < 0)
    )
    return RegimeCell(bucket, len(values), effective, _mean(values), ucb, negative)


# --------------------------------------------------------------------------- report assembly


def _time_order(row: EpisodeOutcome) -> tuple[int, str]:
    return row.entry_ns, row.episode_ref


def _ordered(outcomes: Sequence[EpisodeOutcome]) -> tuple[EpisodeOutcome, ...]:
    if not isinstance(outcomes, tuple | list):
        raise TypeError("episode outcomes are an explicit tuple or list")
    if len(outcomes) > MAX_EPISODES:
        raise ReportInputError(ReportInputCode.TOO_MANY_EPISODES, f"at most {MAX_EPISODES}")
    if any(type(row) is not EpisodeOutcome for row in outcomes):
        raise TypeError("every outcome is an exact EpisodeOutcome")
    rows = tuple(EpisodeOutcome.model_validate(row) for row in outcomes)
    if len({row.episode_ref for row in rows}) != len(rows):
        raise ReportInputError(ReportInputCode.DUPLICATE_EPISODE, "episode references repeat")
    return tuple(sorted(rows, key=_time_order))


def _check_window(job: JobSpec, window: TimeWindow, rows: tuple[EpisodeOutcome, ...]) -> None:
    span = job.experiment.window
    if window.start_ns < span.start_ns or window.end_ns > span.end_ns:
        raise ReportInputError(
            ReportInputCode.WINDOW_OUTSIDE_EXPERIMENT, "evaluated inside the pre-registered window"
        )
    if any(not window.start_ns <= row.entry_ns < window.end_ns for row in rows):
        raise ReportInputError(
            ReportInputCode.ENTRY_OUTSIDE_WINDOW, "every episode enters inside the evaluated window"
        )


def _version_sets(job: JobSpec, rows: tuple[EpisodeOutcome, ...]) -> Decimal | None:
    digests = {row.model_versions_sha256 for row in rows} | {job.context.models.digest()}
    return Decimal(len(digests)) if rows else None


def _regime_cells(
    rows: tuple[EpisodeOutcome, ...], values: tuple[Decimal, ...], *, hac_lags: int | None
) -> tuple[RegimeCell, ...]:
    cells: list[RegimeCell] = []
    for bucket in RegimeBucket:
        positions = tuple(index for index, row in enumerate(rows) if row.regime is bucket)
        cells.append(
            regime_cell(
                bucket,
                tuple(values[index] for index in positions),
                tuple(rows[index].cluster_ref for index in positions),
                hac_lags=hac_lags,
            )
        )
    return tuple(cells)


def _sample_and_evidence(
    job: JobSpec,
    window: TimeWindow,
    rows: tuple[EpisodeOutcome, ...],
    stress: tuple[Decimal, ...],
    cells: tuple[RegimeCell, ...],
    hac_lags: int | None,
) -> list[_Pair]:
    clusters = tuple(row.cluster_ref for row in rows)
    gross = tuple(row.gross_r for row in rows)
    cost = tuple(row.stress_cost_r for row in rows)
    return [
        (
            LabGateMetric.HYPOTHETICAL_ONLY_ROWS.value,
            Decimal(sum(1 for row in rows if row.hypothetical_only)),
        ),
        (LabGateMetric.MODEL_VERSION_SETS.value, _version_sets(job, rows)),
        (LabGateMetric.N_EFF.value, sample_n_eff(stress, clusters, hac_lags=hac_lags)),
        (LabGateMetric.DAYS.value, Decimal((window.end_ns - window.start_ns) // _DAY_NS)),
        (LabGateMetric.REGIMES.value, Decimal(sum(1 for cell in cells if cell.counted))),
        (LabGateMetric.SYMBOLS.value, Decimal(len({row.key for row in rows}))),
        (LabGateMetric.GROSS_OVER_COST.value, gross_over_cost_ratio(gross, cost)),
    ]


def _net_metrics(
    rows: tuple[EpisodeOutcome, ...], values: tuple[Decimal, ...], *, hac_lags: int | None
) -> tuple[tuple[LabGateMetric, Decimal | None], ...]:
    symbols = tuple(row.key.text for row in rows)
    days = tuple(row.utc_day for row in rows)
    regimes = tuple(row.regime.value for row in rows)
    years = tuple(row.utc_year for row in rows)
    clusters = tuple(row.cluster_ref for row in rows)
    return (
        (LabGateMetric.CONCENTRATION_SYMBOL, concentration_share(values, symbols)),
        (LabGateMetric.CONCENTRATION_DAY, concentration_share(values, days)),
        (LabGateMetric.CONCENTRATION_REGIME, concentration_share(values, regimes)),
        (
            LabGateMetric.YEAR_POSITIVE_FRACTION,
            year_positive_share(values, years, clusters, hac_lags=hac_lags),
        ),
    )


def _base_name(metric: LabGateMetric) -> str:
    return BASE_PREFIX + metric.value.removeprefix(STRESS_PREFIX)


def _without_top_symbol(
    rows: tuple[EpisodeOutcome, ...], stress: tuple[Decimal, ...]
) -> list[_Pair]:
    prefix = DISPLAY_PREFIX + "without_top_symbol."
    names = (prefix + "episodes", prefix + "stress_net_r_total", prefix + "stress_net_r_mean")
    symbols = tuple(row.key.text for row in rows)
    positive = [(total, name) for name, total in grouped_returns(stress, symbols) if total > 0]
    if not positive:
        return [(name, None) for name in names]
    top = min(positive, key=lambda item: (-item[0], item[1]))[1]
    kept = tuple(value for value, symbol in zip(stress, symbols, strict=True) if symbol != top)
    return list(zip(names, (Decimal(len(kept)), _display(_total(kept)), _mean(kept)), strict=True))


def _tercile_split(rows: tuple[EpisodeOutcome, ...], stress: tuple[Decimal, ...]) -> list[_Pair]:
    pairs: list[_Pair] = []
    for tercile in Tercile:
        values = tuple(
            value
            for value, row in zip(stress, rows, strict=True)
            if row.liquidity_tercile is tercile
        )
        prefix = f"{DISPLAY_PREFIX}liquidity_tercile.{tercile.value}."
        pairs.extend(
            (
                (prefix + "episodes", Decimal(len(values))),
                (prefix + "stress_net_r_total", _display(_total(values))),
                (prefix + "stress_net_r_mean", _mean(values)),
            )
        )
    return pairs


def _cell_rows(cells: tuple[RegimeCell, ...]) -> list[_Pair]:
    pairs: list[_Pair] = []
    for cell in cells:
        prefix = f"{DISPLAY_PREFIX}regime.{cell.bucket.value}."
        flag = None if cell.negative is None else Decimal(int(cell.negative))
        pairs.extend(
            (
                (prefix + "episodes", Decimal(cell.episodes)),
                (prefix + "n_eff", cell.effective_n),
                (prefix + "stress_net_r_mean", cell.mean_r),
                (prefix + "ucb90", cell.ucb90),
                (prefix + "negative_flag", flag),
            )
        )
    negative = Decimal(sum(1 for cell in cells if cell.negative))
    pairs.append((DISPLAY_PREFIX + "regime_negative_cells", negative))
    return pairs


def _display_metrics(
    rows: tuple[EpisodeOutcome, ...],
    stress: tuple[Decimal, ...],
    trade_count: int,
    cells: tuple[RegimeCell, ...],
) -> list[_Pair]:
    columns = (
        ("gross_r", tuple(row.gross_r for row in rows)),
        ("stress_cost_r", tuple(row.stress_cost_r for row in rows)),
        ("stress_net_r", stress),
        ("base_net_r", tuple(row.base_net_r for row in rows)),
    )
    pairs: list[_Pair] = [(DISPLAY_PREFIX + "episodes", Decimal(len(rows)))]
    for name, values in columns:
        total = _total(values)
        per_trade = None if trade_count == 0 else _display(total / trade_count)
        pairs.append((f"{DISPLAY_PREFIX}{name}_total", _display(total)))
        pairs.append((f"{DISPLAY_PREFIX}{name}_per_trade", per_trade))
    pairs.append((DISPLAY_PREFIX + "stress_net_r_mean", _mean(stress)))
    pairs.append((DISPLAY_PREFIX + "trades_needed", trades_needed(stress)))
    pairs.extend(_without_top_symbol(rows, stress))
    pairs.extend(_tercile_split(rows, stress))
    pairs.extend(_cell_rows(cells))
    return pairs


def build_report(  # noqa: PLR0913 -- Exact job, result, policy evidence and temporal blocks are independent inputs.
    job: JobSpec,
    *,
    sequence: int,
    trade_count: int,
    window: TimeWindow,
    outcomes: Sequence[EpisodeOutcome],
    external: ExternalMetrics,
    hac_lags: int | None,
    blocks: CandidateBlocks | None = None,
    zero_regimes: RegisteredZeroRegimes | None = None,
) -> ReportRecord:
    """The ReportRecord of one job's evaluated episodes, ready for ``lab_gate.evaluate``.

    ``trade_count`` is the job's backtest trade count (an episode holds at least one trade);
    ``window`` is the evaluated window inside the pre-registered one; ``hac_lags`` is explicit.
    """
    for model, value in ((JobSpec, job), (TimeWindow, window), (ExternalMetrics, external)):
        if type(value) is not model:
            raise TypeError("the builder takes its exact typed job, window and external values")
        model.model_validate(value)
    if blocks is not None:
        if type(blocks) is not CandidateBlocks:
            raise TypeError("blocks are exact CandidateBlocks or absent")
        blocks = CandidateBlocks.model_validate(blocks)
        if blocks.candidate_ref != job.trial_ref:
            raise ValueError("synchronized blocks belong to the exact registered trial")
    if zero_regimes is not None:
        if type(zero_regimes) is not RegisteredZeroRegimes:
            raise TypeError("zero regimes are exact registered parameter evidence or absent")
        RegisteredZeroRegimes.model_validate(zero_regimes).require_job(job)
    rows = _ordered(outcomes)
    _check_window(job, window, rows)
    if trade_count < len(rows):
        raise ReportInputError(
            ReportInputCode.TRADES_BELOW_EPISODES, "every episode holds at least one trade"
        )
    stress = tuple(row.stress_net_r for row in rows)
    base = tuple(row.base_net_r for row in rows)
    cells = _regime_cells(rows, stress, hac_lags=hac_lags)
    excluded = () if zero_regimes is None else zero_regimes.buckets
    negative = sum(1 for cell in cells if cell.negative and cell.bucket not in excluded)
    unknown_cell = any(
        cell.episodes >= FLAG_CELL_N_EFF and cell.negative is None and cell.bucket not in excluded
        for cell in cells
    )
    pairs: list[_Pair] = [
        *_sample_and_evidence(job, window, rows, stress, cells, hac_lags),
        (
            LabGateMetric.NEGATIVE_REGIME_CELLS.value,
            None if unknown_cell else Decimal(negative),
        ),
        *((f"stress.return.{index:06d}", value) for index, value in enumerate(stress)),
        *(
            (f"stress.block.{index:06d}", value)
            for index, value in enumerate(() if blocks is None else blocks.scores)
        ),
        *((metric.value, value) for metric, value in _net_metrics(rows, stress, hac_lags=hac_lags)),
        *(
            (_base_name(metric), value)
            for metric, value in _net_metrics(rows, base, hac_lags=hac_lags)
        ),
        *((metric.value, getattr(external, field)) for field, metric in EXTERNAL_METRICS.items()),
        *_display_metrics(rows, stress, trade_count, cells),
    ]
    return ReportRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        sequence=sequence,
        context=job.context,
        trade_count=trade_count,
        metrics=tuple(
            ReportMetric(name=name, value=value)
            for name, value in sorted(pairs, key=lambda pair: pair[0])
        ),
    )
