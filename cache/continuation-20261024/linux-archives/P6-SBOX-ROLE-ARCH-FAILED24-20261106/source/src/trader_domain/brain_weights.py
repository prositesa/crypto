"""The weights of the brains in the forecast pool, and the climatology share (L0).

"How much does each brain's forecast count in the pool tomorrow?" One ``WeightSnapshot`` per
(role, target version, horizon) a day (brain plan task B3; the WEIGHT_SNAPSHOT of task B8), from
each brain's skill estimates (``brain_scoring``), never from trade PnL or a loss streak (M§26,
AP-04, mutation M57: ``BrainSkill`` has no such field).

For each brain ``i`` of the pool:

1. Its estimate: the recent (decayed, half-life 30 days) skill; if the all-time and the recent
   means differ in sign, the one nearer 0. A successor cell adds its predecessor's prior at 30%
   of its n (brain plan C32).
2. Partial pooling: ``theta_i = (n_i * theta_hat_i + n0 * parent) / (n_i + n0)`` with
   ``n0 = 300``; ``se_i = sd_i / sqrt(n_i + n0)``; ``lcb_i = theta_i - 1.2816 se_i`` and
   ``ucb_i = theta_i + 1.2816 se_i``. The parent of a brain's top cell is 0 by default: no skill
   over climatology until the brain's OWN evidence shows it, so a brain is neither lifted by good
   peers nor excluded because of bad ones (a choice recorded in the B3 handoff; task LE3 passes
   the role-level estimate as the parent of its family and regime children).
3. ``q_i = max(0, lcb_i)``; ``lambda_i = 0`` below ``n_eff 150`` (so the weights stay equal below
   the floor, mutation M55), else ``n_i / (n_i + n0)``; the target is
   ``t_i = (1 - lambda_i) / K + lambda_i * q_i / sum q`` (``1 / K`` when ``sum q`` is 0),
   normalised over the K brains that are not excluded.
4. Exclusion: ``ucb_i < 0`` at ``n_eff >= 150`` gives target 0 (the brain keeps forecasting in
   shadow and is still scored).
5. The local model is capped at 0.15 until ``n_eff >= 300`` with ``lcb > 0``; the excess goes to
   the others in proportion. The cap wins over the step cap below.
6. The daily step: the whole move from yesterday's weights towards the targets is scaled so that
   no weight moves by more than 0.10 (mutation M56). The first snapshot takes the targets. When a
   brain joins or leaves, yesterday's weights are first rescaled to the targets' sum; when every
   brain is excluded the targets are all 0 and so is the snapshot (the pool is climatology, B4).

The climatology share ``w_clim`` (``w_clim_next``) stays at 0.25 until the pool's own n_eff
reaches 300; from then on it moves at most 0.1 a day towards the best of {0, 0.1, ..., 0.5} by
log loss over the last 60 days of resolved pool rows (each row pooled with the weights of its own
day, so the choice is walk-forward).

Arithmetic: exact fractions; every weight is then put on the 1E-9 grid by the largest-remainder
rule, so the weights of a snapshot sum to exactly 1 and every cap still holds. The snapshot hash
is the SHA-256 of its canonical JSON. No ``math``, no ``pow`` (brain plan B3).

Owner document: the brain plan of 2026-10-15, task B3 (weights; the quant report, section 5),
    C10 (n_eff >= 150 with LCB90 and shrinkage), C20 (ABSTAIN is absent from the pool, so the
    pool re-normalises over the OK answers, task B4), C21 (the local model at most 0.15), C32
    (successor cells) and section 5.4 (``ensemble.pool.w_clim_initial``,
    ``ensemble.weights.*``, ``ensemble.local.weight_cap``).
Filled in: the early brain (brain plan task B3, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_catalog import FAMILY_OF, ProviderFamily, ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, ModelId
from trader_domain.brain_pack import HORIZONS_S, OutcomeClass
from trader_domain.brain_scoring import (
    DEFAULT_HALF_LIFE_DAYS,
    Z_ONE_SIDED_90,
    Probs,
    ScoreCell,
    ScoreModel,
    SkillEstimate,
    SkillPrior,
    Stat,
    log_loss3,
    probs_of,
    quantised,
)
from trader_domain.brain_targets import DAY_MS
from trader_domain.canonical_json import canonical_bytes

WEIGHTS_SCHEMA_ID: Final = "brain.weights.v1"

DEFAULT_MIN_N_EFF: Final = 150
MIN_MIN_N_EFF: Final = 50
MAX_MIN_N_EFF: Final = 2_000
"""Brain plan section 5.4: ``ensemble.weights.min_n_eff`` default 150, range 50..2000."""
DEFAULT_SHRINK_N0: Final = 300
MIN_SHRINK_N0: Final = 50
MAX_SHRINK_N0: Final = 5_000
"""Brain plan section 5.4: ``ensemble.weights.shrink_n0`` default 300, range 50..5000."""
MIN_HALF_LIFE_DAYS: Final = 7
MAX_HALF_LIFE_DAYS: Final = 365
"""Brain plan section 5.4: ``ensemble.weights.half_life_days`` default 30, range 7..365."""
DEFAULT_STEP_CAP: Final = Decimal("0.10")
MIN_STEP_CAP: Final = Decimal("0.01")
MAX_STEP_CAP: Final = Decimal("0.5")
"""Brain plan section 5.4: ``ensemble.weights.step_cap`` default 0.10, range 0.01..0.5."""
DEFAULT_LOCAL_WEIGHT_CAP: Final = Decimal("0.15")
MAX_LOCAL_WEIGHT_CAP: Final = Decimal("0.3")
"""Brain plan section 5.4 and C21: ``ensemble.local.weight_cap`` default 0.15, range 0..0.3."""
DEFAULT_W_CLIM_INITIAL: Final = Decimal("0.25")
MAX_W_CLIM: Final = Decimal("0.5")
"""Brain plan section 5.4: ``ensemble.pool.w_clim_initial`` default 0.25, range 0..0.5."""
LOCAL_FREE_N_EFF: Final = 300
"""Brain plan B3: the local cap holds until ``n_eff >= 300`` with ``lcb > 0``."""
W_CLIM_FREE_N_EFF: Final = 300
"""Brain plan B3: ``w_clim`` stays at its initial value until the pool's n_eff reaches 300."""
W_CLIM_GRID: Final = tuple(Decimal(tenths) / 10 for tenths in range(6))
"""Brain plan B3: the candidates {0, 0.1, ..., 0.5}."""
W_CLIM_DAILY_STEP: Final = Decimal("0.1")
"""Brain plan B3: ``w_clim`` moves at most 0.1 a day."""
W_CLIM_WINDOW_DAYS: Final = 60
"""Brain plan B3: walk-forward log loss over 60 days."""
DEFAULT_PARENT: Final = Decimal(0)
"""The skill a brain's top cell is shrunk towards: none over climatology (see the docstring)."""
MAX_PARENT: Final = Decimal(2)
"""A paired Brier skill lies in -2..2."""
WEIGHT_UNITS: Final = 1_000_000_000
"""Weights live on the 1E-9 grid (brain plan section 6)."""

_CTX: Final = Context(prec=50)
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)


def _whole(value: object, low: int, high: int, name: str) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")


def _fraction_in(value: object, low: Decimal, high: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or not low <= value <= high:
        raise ValueError(f"{name} must be a Decimal in {low}..{high}")


@dataclass(frozen=True, slots=True)
class WeightPolicy:
    """The ``ensemble.weights.*``, ``ensemble.local.weight_cap`` and
    ``ensemble.pool.w_clim_initial`` settings (brain plan section 5.4).

    Raises:
        ValueError: a value is out of its range.
    """

    min_n_eff: int = DEFAULT_MIN_N_EFF
    shrink_n0: int = DEFAULT_SHRINK_N0
    half_life_days: int = DEFAULT_HALF_LIFE_DAYS
    step_cap: Decimal = DEFAULT_STEP_CAP
    local_weight_cap: Decimal = DEFAULT_LOCAL_WEIGHT_CAP
    w_clim_initial: Decimal = DEFAULT_W_CLIM_INITIAL

    def __post_init__(self) -> None:
        _whole(self.min_n_eff, MIN_MIN_N_EFF, MAX_MIN_N_EFF, "min_n_eff")
        _whole(self.shrink_n0, MIN_SHRINK_N0, MAX_SHRINK_N0, "shrink_n0")
        _whole(self.half_life_days, MIN_HALF_LIFE_DAYS, MAX_HALF_LIFE_DAYS, "half_life_days")
        _fraction_in(self.step_cap, MIN_STEP_CAP, MAX_STEP_CAP, "step_cap")
        _fraction_in(self.local_weight_cap, Decimal(0), MAX_LOCAL_WEIGHT_CAP, "local_weight_cap")
        _fraction_in(self.w_clim_initial, Decimal(0), MAX_W_CLIM, "w_clim_initial")


DEFAULT_WEIGHT_POLICY: Final = WeightPolicy()


class BrainSkill(ScoreModel):
    """One brain of the pool: its cell, its all-time and recent skill, and the prior of its
    predecessor cell (C32). Nothing else: no PnL, no loss streak (mutation M57)."""

    cell: ScoreCell
    all_time: SkillEstimate
    recent: SkillEstimate
    prior: SkillPrior | None = None


class MemberWeight(ScoreModel):
    """One brain's line of a weight snapshot."""

    provider: ProviderId
    model_id: ModelId
    cli_major: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    n_eff: Stat
    skill: Stat
    lcb90: Stat
    ucb90: Stat
    trust: Stat
    target: Stat
    weight: Stat
    excluded: StrictBool
    local_capped: StrictBool


class WeightSnapshot(ScoreModel):
    """The pool weights of one (role, target version, horizon) at ``as_of_ms``."""

    schema_id: Literal["brain.weights.v1"] = WEIGHTS_SCHEMA_ID
    role: Role
    target_version: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    horizon_s: StrictInt
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    min_n_eff: StrictInt
    shrink_n0: StrictInt
    step_cap: Stat
    local_weight_cap: Stat
    parent: Stat
    w_clim: Stat
    members: tuple[MemberWeight, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        providers = [member.provider.value for member in self.members]
        if providers != sorted(set(providers)):
            raise ValueError("members are unique and sorted by provider")
        if sum((member.weight for member in self.members), Decimal(0)) > 1:
            raise ValueError("the weights sum to at most 1")
        return self

    def weight_of(self, provider: ProviderId) -> Decimal:
        """The weight of ``provider`` (0 when it is not a member)."""
        return next((m.weight for m in self.members if m.provider is provider), Decimal(0))

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the snapshot."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The snapshot hash."""
        return hashlib.sha256(self.canonical()).hexdigest()


# --- the steps of the rule ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Estimate:
    """The estimate a member is weighted on (internal): n, mean, variance as fractions."""

    n: Fraction
    mean: Fraction
    variance: Fraction


def _estimate_of(skill: BrainSkill) -> _Estimate:
    """The recent estimate, or the one nearer 0 when the two differ in sign; plus the prior."""
    chosen = skill.recent
    old, new = skill.all_time.mean, skill.recent.mean
    if (old > 0 > new) or (old < 0 < new):
        chosen = skill.all_time if abs(old) <= abs(new) else skill.recent
    n = Fraction(chosen.n_eff)
    total = n * Fraction(chosen.mean)
    sd = Fraction(chosen.sd)
    spread = n * sd * sd
    if skill.prior is not None:
        prior_n = Fraction(skill.prior.n_eff)
        n += prior_n
        total += prior_n * Fraction(skill.prior.mean)
        prior_sd = Fraction(skill.prior.sd)
        spread += prior_n * prior_sd * prior_sd
    if n == 0:
        return _Estimate(_ZERO, _ZERO, _ZERO)
    return _Estimate(n, total / n, spread / n)


def _decimal(value: Fraction) -> Decimal:
    with localcontext(_CTX):
        return Decimal(value.numerator) / Decimal(value.denominator)


@dataclass(slots=True)
class _Member:
    """A member while the rule runs (internal)."""

    skill: BrainSkill
    n: Fraction
    theta: Decimal
    lcb: Decimal
    ucb: Decimal
    trust: Fraction
    excluded: bool
    cap_applies: bool
    capped: bool
    target: Fraction


def _members(skills: Sequence[BrainSkill], policy: WeightPolicy, parent: Fraction) -> list[_Member]:
    estimates = [_estimate_of(skill) for skill in skills]
    n0 = Fraction(policy.shrink_n0)
    members: list[_Member] = []
    for skill, estimate in zip(skills, estimates, strict=True):
        theta = (estimate.n * estimate.mean + n0 * parent) / (estimate.n + n0)
        with localcontext(_CTX):
            se = (_decimal(estimate.variance / (estimate.n + n0))).sqrt()
            theta_d = _decimal(theta)
            lcb = quantised(theta_d - Z_ONE_SIDED_90 * se)
            ucb = quantised(theta_d + Z_ONE_SIDED_90 * se)
        n_q = Fraction(quantised(_decimal(estimate.n)))
        floor_reached = n_q >= policy.min_n_eff
        local = FAMILY_OF[skill.cell.provider] is ProviderFamily.LOCAL
        free = n_q >= LOCAL_FREE_N_EFF and lcb > 0
        members.append(
            _Member(
                skill=skill,
                n=n_q,
                theta=quantised(theta_d),
                lcb=lcb,
                ucb=ucb,
                trust=n_q / (n_q + n0) if floor_reached else _ZERO,
                excluded=floor_reached and ucb < 0,
                cap_applies=local and not free,
                capped=False,
                target=_ZERO,
            )
        )
    return members


def _targets(members: list[_Member]) -> None:
    active = [member for member in members if not member.excluded]
    if not active:
        return
    count = len(active)
    shares = [max(_ZERO, Fraction(member.lcb)) for member in active]
    total_share = sum(shares, _ZERO)
    raw = [
        (_ONE - member.trust) / count
        + member.trust * (share / total_share if total_share else Fraction(1, count))
        for member, share in zip(active, shares, strict=True)
    ]
    total = sum(raw, _ZERO)
    for member, value in zip(active, raw, strict=True):
        member.target = value / total


def _capped(values: list[Fraction], members: Sequence[_Member], cap: Fraction) -> list[Fraction]:
    """``values`` with every capped member at most ``cap``, the excess spread over the others in
    proportion (equally when they all hold 0). Excluded members never receive any."""
    result = list(values)
    fixed: set[int] = set()
    while True:
        over = [
            index
            for index, member in enumerate(members)
            if member.cap_applies and index not in fixed and result[index] > cap
        ]
        if not over:
            return result
        excess = sum((result[index] - cap for index in over), _ZERO)
        for index in over:
            result[index] = cap
            fixed.add(index)
            members[index].capped = True
        receivers = [
            index
            for index, member in enumerate(members)
            if index not in fixed and not member.excluded
        ]
        if not receivers:
            return result
        mass = sum((result[index] for index in receivers), _ZERO)
        for index in receivers:
            share = result[index] / mass if mass else Fraction(1, len(receivers))
            result[index] += excess * share


def _stepped(
    targets: list[Fraction], previous: list[Fraction] | None, step_cap: Fraction
) -> list[Fraction]:
    """Yesterday's weights moved towards the targets, the whole move scaled so that no weight
    moves by more than ``step_cap``. Yesterday's weights are first rescaled to the targets' sum
    (a member that left or joined)."""
    if previous is None:
        return list(targets)
    total_target = sum(targets, _ZERO)
    total_previous = sum(previous, _ZERO)
    if total_previous == 0:
        return list(targets)
    start = [value * total_target / total_previous for value in previous]
    largest = max(abs(target - value) for target, value in zip(targets, start, strict=True))
    scale = _ONE if largest <= step_cap else step_cap / largest
    return [value + scale * (target - value) for target, value in zip(targets, start, strict=True)]


def _on_grid(values: Sequence[Fraction], providers: Sequence[str]) -> list[Decimal]:
    """The values on the 1E-9 grid with their sum kept (largest remainder; ties by provider)."""
    scaled = [value * WEIGHT_UNITS for value in values]
    floors = [int(value) for value in scaled]
    total_units = int(sum(scaled, _ZERO))
    order = sorted(
        range(len(values)), key=lambda index: (-(scaled[index] - floors[index]), providers[index])
    )
    for index in order[: max(0, total_units - sum(floors))]:
        floors[index] += 1
    with localcontext(_CTX):
        return [Decimal(units) / WEIGHT_UNITS for units in floors]


def weight_snapshot(
    skills: Sequence[BrainSkill],
    *,
    previous: WeightSnapshot | None,
    w_clim: Decimal,
    as_of_ms: int,
    policy: WeightPolicy = DEFAULT_WEIGHT_POLICY,
    parent: Decimal = DEFAULT_PARENT,
) -> WeightSnapshot:
    """The pool weights of these brains at ``as_of_ms`` (the rule in the module docstring).

    ``parent`` is the skill every brain's estimate is shrunk towards (0: no skill).

    Raises:
        ValueError: no brain, two brains of one provider, brains of different roles, target
            versions or horizons, a previous snapshot of another pool, or ``w_clim`` out of range.
    """
    if not skills:
        raise ValueError("a weight snapshot needs at least one brain")
    _fraction_in(w_clim, Decimal(0), MAX_W_CLIM, "w_clim")
    ordered = sorted(skills, key=lambda skill: skill.cell.provider.value)
    first = ordered[0].cell
    slot = (first.role, first.target_version, first.horizon_s)
    if any((s.cell.role, s.cell.target_version, s.cell.horizon_s) != slot for s in ordered):
        raise ValueError("the brains of one pool share role, target version and horizon")
    providers = [skill.cell.provider.value for skill in ordered]
    if len(set(providers)) != len(providers):
        raise ValueError("one provider is one voter (two accounts never vote twice, C12)")
    if (
        previous is not None
        and (
            previous.role,
            previous.target_version,
            previous.horizon_s,
        )
        != slot
    ):
        raise ValueError("the previous snapshot belongs to another pool")
    _fraction_in(parent, -MAX_PARENT, MAX_PARENT, "parent")
    members = _members(ordered, policy, Fraction(parent))
    _targets(members)
    cap = Fraction(policy.local_weight_cap)
    targets = _capped([member.target for member in members], members, cap)
    before = (
        None
        if previous is None
        else [Fraction(previous.weight_of(skill.cell.provider)) for skill in ordered]
    )
    weights = _capped(_stepped(targets, before, Fraction(policy.step_cap)), members, cap)
    grid = _on_grid(weights, providers)
    target_grid = _on_grid(targets, providers)
    return WeightSnapshot(
        role=first.role,
        target_version=first.target_version,
        horizon_s=first.horizon_s,
        as_of_ms=as_of_ms,
        min_n_eff=policy.min_n_eff,
        shrink_n0=policy.shrink_n0,
        step_cap=policy.step_cap,
        local_weight_cap=policy.local_weight_cap,
        parent=parent,
        w_clim=w_clim,
        members=tuple(
            MemberWeight(
                provider=member.skill.cell.provider,
                model_id=member.skill.cell.model_id,
                cli_major=member.skill.cell.cli_major,
                n_eff=quantised(_decimal(member.n)),
                skill=member.theta,
                lcb90=member.lcb,
                ucb90=member.ucb,
                trust=quantised(_decimal(member.trust)),
                target=target_value,
                weight=weight,
                excluded=member.excluded,
                local_capped=member.capped,
            )
            for member, target_value, weight in zip(members, target_grid, grid, strict=True)
        ),
    )


# --- the climatology share ----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PoolRow:
    """One resolved (cycle, symbol) of the pool: the brains' part of the pool (pooled with the
    weights of that day, without climatology), the climatology and the outcome. No PnL."""

    cycle_ms: int
    symbol: str
    resolved_ms: int
    brains: Probs
    clim: Probs
    outcome: OutcomeClass

    def __post_init__(self) -> None:
        if type(self.cycle_ms) is not int or not 0 <= self.cycle_ms <= self.resolved_ms:
            raise ValueError("0 <= cycle_ms <= resolved_ms")
        probs_of(*self.brains)
        probs_of(*self.clim)


def _mixed(row: PoolRow, share: Fraction) -> Probs:
    return probs_of(
        *(
            share * clim + (1 - share) * brains
            for clim, brains in zip(row.clim, row.brains, strict=True)
        )
    )


def w_clim_next(
    current: Decimal,
    *,
    pool_n_eff: Decimal,
    rows: Sequence[PoolRow],
    as_of_ms: int,
    policy: WeightPolicy = DEFAULT_WEIGHT_POLICY,
) -> Decimal:
    """Tomorrow's climatology share of the pool (the rule in the module docstring).

    Raises:
        ValueError: ``current`` is not in 0..0.5.
    """
    _fraction_in(current, Decimal(0), MAX_W_CLIM, "current")
    if pool_n_eff < W_CLIM_FREE_N_EFF:
        return policy.w_clim_initial
    earliest = as_of_ms - W_CLIM_WINDOW_DAYS * DAY_MS
    window = sorted(
        (row for row in rows if row.resolved_ms <= as_of_ms and row.cycle_ms >= earliest),
        key=lambda row: (row.cycle_ms, row.symbol),
    )
    if not window:
        return current
    losses: list[tuple[Decimal, Decimal, Decimal]] = []
    for share in W_CLIM_GRID:
        with localcontext(_CTX):
            total = sum(
                (log_loss3(_mixed(row, Fraction(share)), row.outcome) for row in window),
                Decimal(0),
            )
            mean = quantised(total / len(window))
        losses.append((mean, abs(share - current), share))
    best = min(losses)[2]
    move = max(-W_CLIM_DAILY_STEP, min(W_CLIM_DAILY_STEP, best - current))
    return quantised(current + move)
