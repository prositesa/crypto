"""The decision rules of fill calibration (L0): buckets, the signed residual, the haircut, the
guarded lowering, the status label, the queue ahead factor, the maker rule and markouts.

"How wrong is the fill model in this bucket, and what may be done about it?" This module answers
with pure functions over Decimals and integers. It does no I/O, reads no clock, holds no
configuration value and imports nothing above L0; it grants no authority and names no order write.

Owner document: the Phase 12/13 plan (.cache/p12-design/PLAN.md), task BT19 "Fill calibration"
    and section 4.4 (fill model FM2: BASE and STRESS, the queue model, the fill-realism criteria).
Filled in: Phase 13 (AR-P-13), task BT19a: the kernel only. The shell (``FillCalibrator``), the
    ``learn_realism`` extension, the store and the L8 approval path are later BT19 slices.
    Corrected 2026-11-12 (r4d, the r1b review): ``next_label`` takes the pre-live book-walk and
    the LIVE real-fill reference counts separately (``ReferenceFills``), so the pre-live samples
    never carry a bucket to CALIBRATED_LIVE; a lowering is read against the model IN FORCE and
    is never below the evidence bound (``decide_cost_change``). The same day (r4d round 4): the
    step UNCALIBRATED -> CALIBRATED_LIVE is granted on the live rule alone, so a bucket with no
    pre-live fills of its version (GO LIVE on day one, a version bumped after GO LIVE) still
    calibrates from its first real fills (P12 AMENDMENT 1). Corrected again 2026-11-12 (r5a, the
    r4d reviews): lowering evidence carries the ``cost_model_version`` it was formed under and
    ``decide_cost_change`` refuses evidence of any other version (``VERSION_MISMATCH``) before it
    compares the model values, because an equal value does not identify the model in force.

What is deliberately NOT here (recorded debt, never invented):

* The UCB95 of the mean residual and the confidence-sequence upper bound are INPUTS. The LE1
  statistics kernel (``learn_stats``: n_eff, e-process, CUSUM) is not on this base, so this module
  holds no Student-t, normal or any other interval formula. A caller passes the value LE1 formed.
* The ``m_exec`` CUSUM (k 2 bps, ARL0 600) belongs to LE1 and is out of scope.
* The thresholds (``learn.calib.min_fills`` 30, ``learn.calib.lower_min_fills`` 200,
  ``learn.calib.lower_max_step`` 0.10, ``learn.calib.lower_period_days`` 7) are NOT module
  defaults: the keys are not registered yet (the key registry is shared), so every function takes
  an explicit validated ``CalibThresholds``. Registering the four keys is debt of the shell slice.
* A passed lowering decision here is necessary, never sufficient: the plan lowers a cost only
  through L8. This kernel returns the refusal reasons L8 must respect.
* After GO LIVE, which reference the ``lower_min_fills`` (200) lowering fills must come from.
  ``decide_cost_change`` reads ONE count, ``LoweringEvidence.n_fills``, of the version in force.
  A version created after GO LIVE has only live real-fill references (plan BT19: after GO LIVE
  the reference is the real fill against its PAPER twin), but a version created before GO LIVE
  can hold pre-live book-walk fills AND live real fills. Whether such a lowering may rest on the
  pre-live fills (``next_label`` already forbids that mixing for CALIBRATED_LIVE) is debt of the
  BT19 shell that forms the evidence; this kernel does not decide it.

Sign convention (kills mutation M13-07): the residual is ``e_bps = reference_cost_bps -
model_cost_bps``, SIGNED. A positive ``e`` means the reference (the recorded-book walk before GO
LIVE, the real fill against its paper twin after it) cost more than the model said, so the model
is too cheap and a haircut is due. An absolute error would turn a model that is too expensive
into a haircut as well, and is never formed here.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, Inexact, InvalidOperation
from enum import StrEnum
from typing import Final

from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, Side

MAX_INT64: Final = 2**63 - 1
DAY_MS: Final = 86_400_000
BPS: Final = Decimal(10_000)

BUCKET_KEY_VERSION: Final = 1
"""The version of the bucket key's field set; a changed field set is a new version."""

MARKOUT_HORIZONS_S: Final = (1, 10, 60, 300)
"""The markout horizons after a fill, in seconds (plan BT19 tests)."""

MARKOUT_QUANTUM_BPS: Final = Decimal("1E-8")
"""A markout is a quotient, so it is cut once, half even, at this quantum of a basis point."""

SIZE_SHARE_LOW: Final = Decimal("0.01")
SIZE_SHARE_MID: Final = Decimal("0.05")
SIZE_SHARE_LIMIT: Final = Decimal("0.10")
"""The size-share edges of the plan: below 1%, 1-5% and 5-10% of the depth within 50 bps. These
are the bucket grammar itself, not tunable keys."""

_EXACT: Final = Context(prec=6 * DECIMAL_MAX_DIGITS, traps=[Inexact, InvalidOperation])
_QUOTIENT: Final = Context(prec=6 * DECIMAL_MAX_DIGITS, rounding=ROUND_HALF_EVEN)
_ZERO: Final = Decimal(0)


class CalibRefusal(StrEnum):
    """Why a calibration input or step is refused; closed, one member per rule."""

    BAD_INPUT = "BAD_INPUT"
    SIZE_SHARE_ABOVE_LIMIT = "SIZE_SHARE_ABOVE_LIMIT"
    NO_DEPTH = "NO_DEPTH"
    UCB_MISSING = "UCB_MISSING"
    VERSION_MISMATCH = "VERSION_MISMATCH"
    BUCKET_MISMATCH = "BUCKET_MISMATCH"
    TOO_FEW_FILLS = "TOO_FEW_FILLS"
    BOUND_NOT_BELOW_MODEL = "BOUND_NOT_BELOW_MODEL"
    STEP_TOO_LARGE = "STEP_TOO_LARGE"
    INSIDE_PERIOD = "INSIDE_PERIOD"
    CLOCK_REGRESSED = "CLOCK_REGRESSED"
    LABEL_SKIPPED = "LABEL_SKIPPED"
    LABEL_DOWNGRADE = "LABEL_DOWNGRADE"
    LABEL_NOT_LIVE = "LABEL_NOT_LIVE"
    VERSION_REGRESSED = "VERSION_REGRESSED"
    VERSION_BUMP_WITHOUT_RESET = "VERSION_BUMP_WITHOUT_RESET"
    AHEAD_FACTOR_LOWERED_BEFORE_LIVE = "AHEAD_FACTOR_LOWERED_BEFORE_LIVE"
    TOO_FEW_LIVE_FILLS = "TOO_FEW_LIVE_FILLS"
    MODEL_NOT_IN_FORCE = "MODEL_NOT_IN_FORCE"
    PROPOSED_BELOW_BOUND = "PROPOSED_BELOW_BOUND"


class FillCalibrationError(ValueError):
    """A refused calibration input or step; ``reason`` is the closed cause."""

    def __init__(self, reason: CalibRefusal, message: str) -> None:
        """Keep ``reason`` for the caller, which records it."""
        super().__init__(f"{reason.value}: {message}")
        self.reason = reason


class OrderKind(StrEnum):
    """How the calibrated fill came about (plan BT19, bucket field three)."""

    TAKER = "TAKER"
    MAKER = "MAKER"
    STOP_TRIGGER = "STOP_TRIGGER"
    TAKE_PROFIT = "TAKE_PROFIT"


class SizeShare(StrEnum):
    """The fill's size as a share of the depth within 50 bps. There is no member above 10%:
    such a fill is refused (``SIZE_SHARE_ABOVE_LIMIT``), never put in the top bucket."""

    UNDER_1_PCT = "UNDER_1_PCT"
    FROM_1_TO_5_PCT = "FROM_1_TO_5_PCT"
    FROM_5_TO_10_PCT = "FROM_5_TO_10_PCT"


class Tercile(StrEnum):
    """A third of a ranked population (liquidity or volatility); the ranking is the caller's."""

    LOW = "LOW"
    MID = "MID"
    HIGH = "HIGH"


class CalibrationLabel(StrEnum):
    """The status of one bucket's calibration, in its only order."""

    UNCALIBRATED = "UNCALIBRATED"
    CALIBRATED_PRELIVE = "CALIBRATED_PRELIVE"
    CALIBRATED_LIVE = "CALIBRATED_LIVE"


class CostAction(StrEnum):
    """What a proposed cost value does to the current one."""

    RAISED = "RAISED"
    UNCHANGED = "UNCHANGED"
    LOWERED = "LOWERED"
    REFUSED = "REFUSED"


class MakerModelVerdict(StrEnum):
    """Whether the maker fill model still holds against its own STRESS prediction."""

    MODEL_OK = "MODEL_OK"
    MODEL_BROKEN = "MODEL_BROKEN"


_LABEL_RANK: Final = {
    CalibrationLabel.UNCALIBRATED: 0,
    CalibrationLabel.CALIBRATED_PRELIVE: 1,
    CalibrationLabel.CALIBRATED_LIVE: 2,
}


def _bad(message: str) -> FillCalibrationError:
    return FillCalibrationError(CalibRefusal.BAD_INPUT, message)


def _decimal(value: object, name: str) -> Decimal:
    """``value`` as a bounded finite Decimal (never a float, an int or a bool)."""
    if type(value) is not Decimal or not value.is_finite():
        raise _bad(f"{name} must be a finite Decimal")
    if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS or (
        value and abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise _bad(f"{name} is beyond the Decimal bounds")
    return value


def _non_negative(value: object, name: str) -> Decimal:
    number = _decimal(value, name)
    if number < 0:
        raise _bad(f"{name} must not be negative")
    return number


def _positive(value: object, name: str) -> Decimal:
    number = _decimal(value, name)
    if number <= 0:
        raise _bad(f"{name} must be positive")
    return number


def _whole(value: object, name: str, minimum: int) -> int:
    """``value`` as an int (never a bool) in ``minimum .. MAX_INT64``."""
    if type(value) is not int or not minimum <= value <= MAX_INT64:
        raise _bad(f"{name} must be a whole number of at least {minimum}")
    return value


def _flag(value: object, name: str) -> bool:
    if type(value) is not bool:
        raise _bad(f"{name} must be a bool")
    return value


@dataclass(frozen=True, slots=True)
class CalibHaircutThresholds:
    """BT19's sole runtime threshold; cost-change limits belong to LE6/L8."""

    min_fills: int

    def __post_init__(self) -> None:
        _whole(self.min_fills, "min_fills", 1)


@dataclass(frozen=True, slots=True)
class CalibThresholds:
    """The four ``learn.calib.*`` thresholds, explicit and validated; there are no defaults.

    ``lower_max_step`` is a fraction of the current value (0.10 is ten percent) and must lie
    strictly between 0 and 1. ``lower_min_fills`` is never below ``min_fills``: a cost is not
    lowered on less evidence than the haircut itself needs.
    """

    min_fills: int
    lower_min_fills: int
    lower_max_step: Decimal
    lower_period_days: int

    def __post_init__(self) -> None:
        """Refuse a threshold outside its domain."""
        _whole(self.min_fills, "min_fills", 1)
        _whole(self.lower_min_fills, "lower_min_fills", 1)
        if self.lower_min_fills < self.min_fills:
            raise _bad("lower_min_fills must not be below min_fills")
        step = _decimal(self.lower_max_step, "lower_max_step")
        if not 0 < step < 1:
            raise _bad("lower_max_step must lie strictly between 0 and 1")
        _whole(self.lower_period_days, "lower_period_days", 1)
        if self.lower_period_days * DAY_MS > MAX_INT64:
            raise _bad("lower_period_days is beyond the clock range")

    @property
    def lower_period_ms(self) -> int:
        """The lowering period in exchange-clock milliseconds."""
        return self.lower_period_days * DAY_MS


def _thresholds(value: object) -> CalibThresholds:
    if type(value) is not CalibThresholds:
        raise _bad("thresholds must be a CalibThresholds record")
    return value


def classify_size_share(fill_size: Decimal, depth_within_50bps: Decimal) -> SizeShare:
    """The size-share bucket of ``fill_size`` against the depth within 50 bps, exactly.

    The edges belong to the upper bucket, except the last: a share of exactly 1% is
    ``FROM_1_TO_5_PCT``, exactly 5% is ``FROM_5_TO_10_PCT`` and exactly 10% is still
    ``FROM_5_TO_10_PCT``. No quotient is formed: the share is compared as ``fill_size`` against
    ``edge x depth``, which is exact in Decimal.

    Raises:
        FillCalibrationError: ``NO_DEPTH`` for a depth of zero, ``SIZE_SHARE_ABOVE_LIMIT`` for a
            share above 10% (such a fill has no bucket), ``BAD_INPUT`` otherwise.
    """
    size = _positive(fill_size, "fill_size")
    depth = _non_negative(depth_within_50bps, "depth_within_50bps")
    if depth == 0:
        raise FillCalibrationError(CalibRefusal.NO_DEPTH, "no depth within 50 bps")
    if size > _EXACT.multiply(SIZE_SHARE_LIMIT, depth):
        raise FillCalibrationError(
            CalibRefusal.SIZE_SHARE_ABOVE_LIMIT, "the fill is above 10% of the depth within 50 bps"
        )
    if size < _EXACT.multiply(SIZE_SHARE_LOW, depth):
        return SizeShare.UNDER_1_PCT
    if size < _EXACT.multiply(SIZE_SHARE_MID, depth):
        return SizeShare.FROM_1_TO_5_PCT
    return SizeShare.FROM_5_TO_10_PCT


@dataclass(frozen=True, slots=True)
class CalibBucket:
    """One calibration bucket: (family, liquidity tercile, order kind, size share, volatility
    tercile). The family is a known one; ``UNKNOWN`` has no bucket."""

    family: ContractFamily
    liquidity: Tercile
    order_kind: OrderKind
    size_share: SizeShare
    volatility: Tercile

    def __post_init__(self) -> None:
        """Refuse a field that is not the exact closed member."""
        if type(self.family) is not ContractFamily or not self.family.is_known:
            raise _bad("a bucket needs a known contract family")
        if type(self.liquidity) is not Tercile or type(self.volatility) is not Tercile:
            raise _bad("a bucket needs liquidity and volatility terciles")
        if type(self.order_kind) is not OrderKind:
            raise _bad("a bucket needs an order kind")
        if type(self.size_share) is not SizeShare:
            raise _bad("a bucket needs a size share")

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the bucket (its identity in a store or a report)."""
        return canonical_bytes(self._plain())

    @property
    def key(self) -> str:
        """The lower-case hex SHA-256 of ``canonical()``."""
        return canonical_sha256(self._plain())

    def _plain(self) -> dict[str, object]:
        return {
            "family": self.family.value,
            "liquidity": self.liquidity.value,
            "order_kind": self.order_kind.value,
            "size_share": self.size_share.value,
            "v": BUCKET_KEY_VERSION,
            "volatility": self.volatility.value,
        }


def _bucket(value: object) -> CalibBucket:
    if type(value) is not CalibBucket:
        raise _bad("a CalibBucket record is required")
    return value


def signed_residual_bps(reference_cost_bps: Decimal, model_cost_bps: Decimal) -> Decimal:
    """``e = reference_cost_bps - model_cost_bps``, signed and exact (never an absolute value)."""
    reference = _decimal(reference_cost_bps, "reference_cost_bps")
    model = _decimal(model_cost_bps, "model_cost_bps")
    return _EXACT.subtract(reference, model)


@dataclass(frozen=True, slots=True)
class CalibSample:
    """One calibrated fill: its bucket, the cost-model version it was costed under and the two
    costs in bps. The sample belongs to that version only."""

    bucket: CalibBucket
    cost_model_version: int
    reference_cost_bps: Decimal
    model_cost_bps: Decimal

    def __post_init__(self) -> None:
        """Refuse a sample whose fields are not exact."""
        _bucket(self.bucket)
        _whole(self.cost_model_version, "cost_model_version", 1)
        _decimal(self.reference_cost_bps, "reference_cost_bps")
        _decimal(self.model_cost_bps, "model_cost_bps")

    @property
    def e_bps(self) -> Decimal:
        """The signed residual of this sample."""
        return signed_residual_bps(self.reference_cost_bps, self.model_cost_bps)


def admit_sample(bucket: CalibBucket, cost_model_version: int, sample: CalibSample) -> Decimal:
    """The signed residual of ``sample`` if it belongs to ``bucket`` at ``cost_model_version``.

    Versions are never pooled: a sample costed under another version is refused, older or newer.

    Raises:
        FillCalibrationError: ``VERSION_MISMATCH``, ``BUCKET_MISMATCH`` or ``BAD_INPUT``.
    """
    target = _bucket(bucket)
    version = _whole(cost_model_version, "cost_model_version", 1)
    if type(sample) is not CalibSample:
        raise _bad("a CalibSample record is required")
    if sample.cost_model_version != version:
        raise FillCalibrationError(
            CalibRefusal.VERSION_MISMATCH, "a sample of another cost-model version is never pooled"
        )
    if sample.bucket != target:
        raise FillCalibrationError(CalibRefusal.BUCKET_MISMATCH, "the sample is of another bucket")
    return sample.e_bps


def calibration_bound_bps(value: object) -> Decimal:
    """LE1 derived upper bound: finite native Decimal without exchange-input bounds."""
    if type(value) is not Decimal or not value.is_finite():
        raise _bad("the original LE1 upper bound must be a finite Decimal")
    return value


def haircut_bps(
    n_fills: int,
    ucb95_mean_e_bps: Decimal | None,
    thresholds: CalibThresholds | CalibHaircutThresholds,
) -> Decimal | None:
    """The haircut of a bucket: ``max(0, UCB95(mean e))`` from ``min_fills`` fills on.

    Below ``min_fills`` there is NO haircut (``None``, which is not zero: the bucket is
    UNCALIBRATED and its gates use the STRESS costs). ``ucb95_mean_e_bps`` is the upper 95% bound
    of the mean signed residual as the LE1 statistics kernel formed it; this function forms no
    interval. It may be ``None`` only below ``min_fills``.

    Raises:
        FillCalibrationError: ``UCB_MISSING`` at or above ``min_fills`` without a bound,
            ``BAD_INPUT`` otherwise.
    """
    if type(thresholds) not in (CalibThresholds, CalibHaircutThresholds):
        raise _bad("haircut thresholds must carry validated min_fills")
    limits = thresholds
    fills = _whole(n_fills, "n_fills", 0)
    bound = None if ucb95_mean_e_bps is None else calibration_bound_bps(ucb95_mean_e_bps)
    if fills < limits.min_fills:
        return None
    if bound is None:
        raise FillCalibrationError(CalibRefusal.UCB_MISSING, "the UCB95 of the mean is required")
    return max(_ZERO, bound)


@dataclass(frozen=True, slots=True)
class LoweringEvidence:
    """What a lowering must show: the fills of the bucket, the confidence-sequence upper bound
    of the cost and the model cost it was compared with (both in bps), the ``cost_model_version``
    of that model, and the exchange clock in ms. ``model_bps`` and ``cost_model_version`` name
    the model the evidence was formed against: a lowering reads the evidence only when that
    model is the one IN FORCE, the same version and the same value (``decide_cost_change``)."""

    n_fills: int
    cs_upper_bound_bps: Decimal
    model_bps: Decimal
    cost_model_version: int
    now_ms: int
    last_lowering_ms: int | None

    def __post_init__(self) -> None:
        """Refuse evidence whose fields are not exact."""
        _whole(self.n_fills, "n_fills", 0)
        _decimal(self.cs_upper_bound_bps, "cs_upper_bound_bps")
        _decimal(self.model_bps, "model_bps")
        _whole(self.cost_model_version, "cost_model_version", 1)
        _whole(self.now_ms, "now_ms", 0)
        if self.last_lowering_ms is not None:
            _whole(self.last_lowering_ms, "last_lowering_ms", 0)


@dataclass(frozen=True, slots=True)
class CostChange:
    """The outcome of a proposed cost value: the action, the value now in force and, for
    ``REFUSED`` only, the reason. A refused change keeps the current value."""

    action: CostAction
    value_bps: Decimal
    refusal: CalibRefusal | None


def _evidence_refusal(
    current: Decimal,
    proposed: Decimal,
    evidence: LoweringEvidence,
    limits: CalibThresholds,
    *,
    version: int,
) -> CalibRefusal | None:
    """The first evidence rule a lowering breaks, or ``None``: enough fills, evidence formed
    against the model IN FORCE (its version, then its value), its bound below that model, and
    no value below the bound."""
    if evidence.n_fills < limits.lower_min_fills:
        return CalibRefusal.TOO_FEW_FILLS
    if evidence.cost_model_version != version:
        return CalibRefusal.VERSION_MISMATCH
    if evidence.model_bps != current:
        return CalibRefusal.MODEL_NOT_IN_FORCE
    if not evidence.cs_upper_bound_bps < evidence.model_bps:
        return CalibRefusal.BOUND_NOT_BELOW_MODEL
    if proposed < evidence.cs_upper_bound_bps:
        return CalibRefusal.PROPOSED_BELOW_BOUND
    return None


def _lowering_refusal(
    current: Decimal,
    proposed: Decimal,
    evidence: LoweringEvidence,
    limits: CalibThresholds,
    *,
    version: int,
) -> CalibRefusal | None:
    """The first rule a lowering breaks, in the order of ``decide_cost_change``, or ``None``."""
    refusal = _evidence_refusal(current, proposed, evidence, limits, version=version)
    if refusal is not None:
        return refusal
    if _EXACT.subtract(current, proposed) > _EXACT.multiply(limits.lower_max_step, current):
        return CalibRefusal.STEP_TOO_LARGE
    last = evidence.last_lowering_ms
    if last is not None:
        if evidence.now_ms < last:
            return CalibRefusal.CLOCK_REGRESSED
        if evidence.now_ms - last < limits.lower_period_ms:
            return CalibRefusal.INSIDE_PERIOD
    return None


def decide_cost_change(
    current_bps: Decimal,
    proposed_bps: Decimal,
    evidence: LoweringEvidence | None,
    thresholds: CalibThresholds,
    *,
    current_version: int,
) -> CostChange:
    """Whether ``proposed_bps`` replaces ``current_bps`` (both non-negative cost values in bps).

    ``current_bps`` is the model cost IN FORCE for the bucket and ``current_version`` its
    ``cost_model_version`` (explicit, no default); ``proposed_bps`` is the value that would
    replace it. A raise applies at once (TIGHTEN) and needs no evidence. A lowering is allowed
    only when ALL hold, checked in this order:

    1. at least ``lower_min_fills`` fills (``TOO_FEW_FILLS``);
    2. the evidence was formed under the version in force: ``evidence.cost_model_version``
       equals ``current_version`` (``VERSION_MISMATCH``, older or newer). Versions are never
       pooled (plan BT19), and an equal value does not identify the model: a bucket at 5 bps in
       v1, raised to 5.5 bps (v2) and lowered back to 5 bps (v3), has the value of v1 again, but
       the evidence of v1 is not evidence of v3;
    3. the evidence was formed against the value in force: ``evidence.model_bps`` equals
       ``current_bps`` by value (``MODEL_NOT_IN_FORCE``), so the plan's "CS upper bound below the
       model" (BT19 line 1269) is read against the model IN FORCE (rules 2 and 3 together), never
       another one;
    4. the confidence-sequence upper bound strictly below that model (``BOUND_NOT_BELOW_MODEL``);
    5. ``proposed_bps`` at or above the confidence-sequence upper bound
       (``PROPOSED_BELOW_BOUND``): a cost is never lowered below what the evidence supports. The
       plan does not define this rule; it is THIS kernel's choice, the fail-safe default;
    6. a step of at most ``lower_max_step`` of the current value (``STEP_TOO_LARGE``);
    7. the last lowering at least ``lower_period_days`` ago on the exchange clock
       (``CLOCK_REGRESSED`` when the clock went back, else ``INSIDE_PERIOD``).

    Otherwise the change is ``REFUSED`` with the first broken rule and the current value stays
    (kills M13-03). A lowering without evidence is ``BAD_INPUT``, and so is a ``current_version``
    that is not a whole number of at least 1, whatever the change. An allowed lowering still
    needs L8 (module docstring).
    """
    limits = _thresholds(thresholds)
    version = _whole(current_version, "current_version", 1)
    current = _non_negative(current_bps, "current_bps")
    proposed = _non_negative(proposed_bps, "proposed_bps")
    if proposed > current:
        return CostChange(CostAction.RAISED, proposed, None)
    if proposed == current:
        return CostChange(CostAction.UNCHANGED, current, None)
    if type(evidence) is not LoweringEvidence:
        raise _bad("a lowering needs a LoweringEvidence record")
    refusal = _lowering_refusal(current, proposed, evidence, limits, version=version)
    if refusal is not None:
        return CostChange(CostAction.REFUSED, current, refusal)
    return CostChange(CostAction.LOWERED, proposed, None)


@dataclass(frozen=True, slots=True)
class ReferenceFills:
    """The fills of one bucket at ONE cost-model version, counted by their reference (plan BT19:
    "the recorded-book walk at t_m before GO LIVE, and the real fill against its PAPER twin after
    GO LIVE").

    ``prelive`` counts the pre-live book-walk reference fills; ``live`` counts the LIVE real-fill
    reference fills. Both are explicit (no default) and one never stands in for the other.
    """

    prelive: int
    live: int

    def __post_init__(self) -> None:
        """Refuse a count that is not a whole number of at least 0."""
        _whole(self.prelive, "prelive", 0)
        _whole(self.live, "live", 0)


def _reference_fills(value: object) -> ReferenceFills:
    if type(value) is not ReferenceFills:
        raise _bad("reference_fills must be a ReferenceFills record")
    return value


def _label_refusal(
    current: CalibrationLabel,
    requested: CalibrationLabel,
    fills: ReferenceFills,
    limit: int,
    *,
    live: bool,
) -> CalibRefusal | None:
    """The rule a same-version label step breaks, or ``None``.

    The only two-rank step is UNCALIBRATED -> CALIBRATED_LIVE. It reads the same live rule as
    the step from CALIBRATED_PRELIVE (``min_fills`` LIVE real-fill reference fills and GO LIVE)
    and is a skip of CALIBRATED_PRELIVE (``LABEL_SKIPPED``) only when that rule is not met. On
    this step ``TOO_FEW_LIVE_FILLS`` and ``LABEL_NOT_LIVE`` are folded into ``LABEL_SKIPPED`` on
    purpose (see ``next_label``).
    """
    step = _LABEL_RANK[requested] - _LABEL_RANK[current]
    if step < 0:
        return CalibRefusal.LABEL_DOWNGRADE
    if step == 0:
        return None
    to_live = requested is CalibrationLabel.CALIBRATED_LIVE
    rules = (
        (not to_live and fills.prelive < limit, CalibRefusal.TOO_FEW_FILLS),
        (to_live and fills.live < limit, CalibRefusal.TOO_FEW_LIVE_FILLS),
        (to_live and not live, CalibRefusal.LABEL_NOT_LIVE),
    )
    broken = next((reason for failed, reason in rules if failed), None)
    if step > 1 and broken is not None:
        return CalibRefusal.LABEL_SKIPPED
    return broken


def next_label(
    current: CalibrationLabel,
    requested: CalibrationLabel,
    *,
    current_version: int,
    requested_version: int,
    reference_fills: ReferenceFills,
    live: bool,
    thresholds: CalibThresholds,
) -> CalibrationLabel:
    """The label after one transition, or a refusal.

    Under one ``cost_model_version`` the label only stays or moves up
    (UNCALIBRATED, CALIBRATED_PRELIVE, CALIBRATED_LIVE), never down. ``reference_fills`` holds
    the two counts of that version. The step to CALIBRATED_PRELIVE needs ``min_fills`` pre-live
    book-walk fills (``TOO_FEW_FILLS``); the step to CALIBRATED_LIVE needs ``min_fills`` LIVE
    real-fill reference fills (``TOO_FEW_LIVE_FILLS``) and GO LIVE (``LABEL_NOT_LIVE``), in this
    order, because its reference is the real fill: the pre-live samples never carry a bucket to
    CALIBRATED_LIVE. A version bump is the only way down: it resets the label to UNCALIBRATED and
    nothing else, because the fills of the old version are never pooled.

    CALIBRATED_LIVE reads the same live rule from UNCALIBRATED as from CALIBRATED_PRELIVE: the
    step UNCALIBRATED -> CALIBRATED_LIVE is granted when ``live`` is True and the version has
    ``min_fills`` live real-fill reference fills, whatever its pre-live count; the live reference
    is the stronger evidence, and CALIBRATED_LIVE never rests on the pre-live samples. When that
    rule is not met the step skips CALIBRATED_PRELIVE and is refused as ``LABEL_SKIPPED``.
    Sources: P12 AMENDMENT 1 (GO LIVE with no paper period; "Fill-model calibration (section
    4.4) now learns from the first real fills; until it has enough, reports keep the label
    UNCALIBRATED") and readme-answers "Live from the first day, learning as we go" (learning
    runs on live trades from the first one); plan BT19 (after GO LIVE the reference is the real
    fill against its PAPER twin, and every change bumps ``cost_model_version``). A bucket under
    GO LIVE with no pre-live fills of its current version (GO LIVE on day one, or a version
    bumped after GO LIVE) therefore calibrates on its first ``min_fills`` real fills; until then
    it stays UNCALIBRATED and its gates use the STRESS costs.

    The refusal of the two-rank step is DELIBERATELY ``LABEL_SKIPPED`` only: it never reports
    ``TOO_FEW_LIVE_FILLS`` or ``LABEL_NOT_LIVE``, as the one-rank step from CALIBRATED_PRELIVE
    does. The reason: the two-rank step exists only as the live-rule exception to the no-skip
    rule, so when the exception does not hold, the rule that is broken is the no-skip rule
    itself, and the refusal names that one closed rule. Nothing the caller needs is lost: which
    part of the live rule failed is a function of inputs the caller already holds
    (``reference_fills.live`` against ``min_fills`` and its own ``live`` flag), and the outcome
    is the same fail-safe one either way (the label stays UNCALIBRATED and the gates keep the
    STRESS costs).

    Raises:
        FillCalibrationError: the broken rule, or ``BAD_INPUT``.
    """
    limits = _thresholds(thresholds)
    if type(current) is not CalibrationLabel or type(requested) is not CalibrationLabel:
        raise _bad("labels must be CalibrationLabel members")
    old = _whole(current_version, "current_version", 1)
    new = _whole(requested_version, "requested_version", 1)
    fills = _reference_fills(reference_fills)
    is_live = _flag(live, "live")
    if new < old:
        raise FillCalibrationError(CalibRefusal.VERSION_REGRESSED, "a version never goes back")
    if new > old:
        if requested is not CalibrationLabel.UNCALIBRATED:
            raise FillCalibrationError(
                CalibRefusal.VERSION_BUMP_WITHOUT_RESET, "a new version starts UNCALIBRATED"
            )
        return CalibrationLabel.UNCALIBRATED
    refusal = _label_refusal(current, requested, fills, limits.min_fills, live=is_live)
    if refusal is not None:
        raise FillCalibrationError(refusal, f"{current.value} to {requested.value} is refused")
    return requested


def decide_ahead_factor(current: Decimal, proposed: Decimal, *, live: bool) -> Decimal:
    """The queue ahead factor in force after ``proposed``.

    Before GO LIVE ``paper.queue.ahead_factor`` only rises (a larger queue ahead is the
    conservative side); an equal value is a no-op. After GO LIVE this rule does not bind.

    Raises:
        FillCalibrationError: ``AHEAD_FACTOR_LOWERED_BEFORE_LIVE``, or ``BAD_INPUT``.
    """
    old = _positive(current, "current ahead factor")
    new = _positive(proposed, "proposed ahead factor")
    if not _flag(live, "live") and new < old:
        raise FillCalibrationError(
            CalibRefusal.AHEAD_FACTOR_LOWERED_BEFORE_LIVE,
            "the queue ahead factor only rises before live",
        )
    return new


def _rate(value: object, name: str) -> Decimal:
    number = _decimal(value, name)
    if not 0 <= number <= 1:
        raise _bad(f"{name} must lie in 0 .. 1")
    return number


def maker_model_verdict(
    observed_fill_rate: Decimal, stress_predicted_fill_rate: Decimal
) -> MakerModelVerdict:
    """``MODEL_BROKEN`` when the observed maker fill rate is strictly below the STRESS
    prediction (STRESS is the pessimistic side, so the model has no room left), else MODEL_OK."""
    observed = _rate(observed_fill_rate, "observed_fill_rate")
    predicted = _rate(stress_predicted_fill_rate, "stress_predicted_fill_rate")
    if observed < predicted:
        return MakerModelVerdict.MODEL_BROKEN
    return MakerModelVerdict.MODEL_OK


def effective_m_exec(order_kind: OrderKind, verdict: MakerModelVerdict, m_exec: Decimal) -> Decimal:
    """``m_exec`` for an entry of ``order_kind``: zero for a MAKER entry while the maker model
    is MODEL_BROKEN, unchanged otherwise. ``m_exec`` is a non-negative multiplier whose own
    domain LE6 owns."""
    if type(order_kind) is not OrderKind or type(verdict) is not MakerModelVerdict:
        raise _bad("an order kind and a maker verdict are required")
    value = _non_negative(m_exec, "m_exec")
    if order_kind is OrderKind.MAKER and verdict is MakerModelVerdict.MODEL_BROKEN:
        return _ZERO
    return value


def markout_times_ms(fill_time_ms: int) -> tuple[int, ...]:
    """The exchange-clock times (ms) at which the markouts of a fill are read."""
    start = _whole(fill_time_ms, "fill_time_ms", 0)
    times = tuple(start + horizon * 1000 for horizon in MARKOUT_HORIZONS_S)
    if times[-1] > MAX_INT64:
        raise _bad("fill_time_ms is beyond the clock range")
    return times


def signed_markout_bps(side: Side, fill_price: Decimal, later_price: Decimal) -> Decimal:
    """The signed markout of a fill in bps: ``sign x (later - fill) / fill x 10^4``.

    ``sign`` is +1 for BUY and -1 for SELL, so a positive markout is a price that moved in the
    fill's favour and a negative one is adverse selection. The quotient is cut once, half even,
    at ``MARKOUT_QUANTUM_BPS``.
    """
    if side is Side.BUY:
        sign = 1
    elif side is Side.SELL:
        sign = -1
    else:
        raise _bad("a markout needs side BUY or SELL")
    fill = _positive(fill_price, "fill_price")
    later = _positive(later_price, "later_price")
    move = _EXACT.multiply(_EXACT.subtract(later, fill), sign)
    markout = _QUOTIENT.divide(_EXACT.multiply(move, BPS), fill).quantize(
        MARKOUT_QUANTUM_BPS, rounding=ROUND_HALF_EVEN, context=_QUOTIENT
    )
    if markout and markout.adjusted() > DECIMAL_MAX_EXPONENT:
        raise _bad("the markout is beyond the Decimal bounds")
    return markout
