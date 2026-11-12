"""Champion/Challenger verdict kernel for MAJOR versions (L0; learning plan LE13a, Phase 16).

"Given the owner's promotion policy, the niche metrics of a challenger and of the champion of its
niche, the paired lower bound, the e-values of the concurrent challengers and the evidence rows:
is this challenger moved up, held, refused, or waiting for the owner's approval?" A pure reducer
over values the caller supplies. It reads no clock and no file, calls nothing, stores nothing and
registers no setting key; it imports the standard library only.

* Policy (learning plan 5.9 and section 8, "fail closed"). ``policy_from_values`` reads exactly
  the keys of ``POLICY_KEYS`` from a mapping (other keys are ignored), in that order. A missing
  key, a value of another type or a value outside its domain is refused with
  ``SYS.POLICY_INCOMPLETE`` naming the key, and nothing is promoted: no key has a default here.
  The owner's proposed defaults (LR 8.3 as amended by plan 5.9) are margin 0.10, every member
  ``REQUIRED``, minimum improvement 0, tail quantile 0.05, at most 3 concurrent challengers,
  interval level 0.95 and no approval tap. Numbers are ``Decimal``, the count is ``int`` and the
  switch is ``bool``, each of exactly that type.
  Reading: the e-BH level is ``alpha = 1 - promo.ci_level`` (0.05 at the proposed default).
* The no-worse members (LR 8.3 key table, LR-32 rows 2 and 9). ``noworse_metrics`` holds ONE
  margin, a number that cannot be waived (it is not a criterion; its members are). Its members
  are the keys ``promo.gate.vs_champion.noworse_metrics.<member>`` in LR 8.3 order, ``drawdown``,
  ``tail_cvar``, ``fee_slippage_drag``, ``stability`` and ``regime_robustness``, spelt as the
  LR-32 register of ``trader_domain.promo_pin`` spells them and mapped in that order to the rows
  ``drawdown_noworse``, ``cvar_noworse``, ``cost_drag_noworse``, ``stability_noworse`` and
  ``regime_robustness_noworse``. Each member is the text ``REQUIRED`` (the veto is graded) or
  ``NOT_REQUIRED`` (the LR-25 waiver: the row is NOT_APPLIED, never graded, and marked
  ``waived`` so the waiver is recorded with the verdict; LR-32 row 9 classes it LOOSEN). The
  paired primary is a criterion as well: ``promo.gate.vs_champion.min_improvement`` may be
  ``NOT_REQUIRED``, with the same waived row.
* Tail risk. ``cvar_r`` is the mean of the worst ``ceil(q * n)`` outcomes in R, returned as a
  loss magnitude (the negated mean, so a larger number is a worse tail).
* Vetoes (M§37, LR-24 a). Drawdown, tail CVaR, cost drag, stability and regime robustness of the
  challenger (each whose member is ``REQUIRED``; a waived member's row is not graded) are each no
  worse than the champion's by more than the relative margin, sign-safe:
  a lower-is-better metric passes iff ``x <= champion + margin * |champion|``, a higher-is-better
  one iff ``x >= champion - margin * |champion|``. Sharpe and return are carried for the report
  and are never read by a criterion. Drawdown is an input: this module does not compute it.
* Sign convention of the lower-is-better vetoes. ``drawdown`` is a non-negative magnitude, the
  fraction of peak equity lost (plan 5.9 ``drawdown <= 0.30``, the risk ladder's
  ``drawdown=0.15``): a negative drawdown is refused with ``INPUT`` in ``NicheMetrics``, never
  compared, for the challenger and the champion alike. ``cvar`` is the loss magnitude of
  ``cvar_r`` and ``cost_drag`` the fee and slippage cost; both are signed on purpose: a tail whose
  worst outcomes are gains gives a negative ``cvar`` and fee rebates or price improvement give a
  negative ``cost_drag`` (a fee rate may be negative, ``risk_inputs``), so neither is refused for
  its sign and the sign-safe bound above grades them.
* Paired primary (LR-24 b). With a champion, the lower bound of the paired difference (an input)
  must be strictly above ``promo.gate.vs_champion.min_improvement`` (unless that key is
  ``NOT_REQUIRED``). Without a champion the vetoes and the paired primary are NOT_APPLIED and the
  absolute criteria alone decide; a waiver still marks its row ``waived``.
* Several challengers (plan 5.9; Wang and Ramdas 2022). ``e_bh`` selects the ``k*`` largest
  e-values, ``k* = max{k : e_(k) >= K / (alpha * k)}``, ordered by (-e, id). For one challenger
  it is the absolute e-process test ``e >= 1 / alpha``. More challengers than
  ``promo.max_concurrent_challengers`` are refused.
* Evidence (LR-25 and plan LE13). A row flagged HYPOTHETICAL, LEAKY_REPLAY or QUALITY_FLAGGED,
  a row not recorded strictly after the last demotion, and an empty evidence set give REJECT
  before any criterion is graded.
* Loss-event hold (LR-47). A move that raises allocation while a loss event is active is HOLD
  with the criterion ``loss_event_inactive`` failed. The flag is an input; it is never computed
  here.
* Approval. ``promo.require_user_approval`` turns PROMOTE into AWAIT_APPROVAL.

Arithmetic is ``Decimal``. Every value a decision is compared with (the e-BH product
``e * alpha * k``, a veto bound, ``1 - promo.ci_level``, the tail count ``q * n`` and the tail
sum) is computed under ``_EXACT``, a wide context that traps Inexact and Rounded: the result is
the exact number or the typed refusal ``INEXACT``, never a rounded one, and comparisons of
``Decimal`` values are exact. Only the tail mean's one division is rounded (precision 34,
ROUND_HALF_EVEN, ``_CTX``). The verdict codes are this kernel's reasons;
the only GLOSSARY code it names is ``SYS.POLICY_INCOMPLETE``. Criterion failures are named rows,
not codes (GLOSSARY, ``PROMO`` row).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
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
from typing import Final, NoReturn

KEY_NOWORSE_MARGIN: Final = "promo.gate.vs_champion.noworse_metrics"
KEY_NOWORSE_DRAWDOWN: Final = f"{KEY_NOWORSE_MARGIN}.drawdown"
KEY_NOWORSE_TAIL_CVAR: Final = f"{KEY_NOWORSE_MARGIN}.tail_cvar"
KEY_NOWORSE_FEE_SLIPPAGE_DRAG: Final = f"{KEY_NOWORSE_MARGIN}.fee_slippage_drag"
KEY_NOWORSE_STABILITY: Final = f"{KEY_NOWORSE_MARGIN}.stability"
KEY_NOWORSE_REGIME_ROBUSTNESS: Final = f"{KEY_NOWORSE_MARGIN}.regime_robustness"
KEY_MIN_IMPROVEMENT: Final = "promo.gate.vs_champion.min_improvement"
KEY_TAIL_Q: Final = "promo.tail_q"
KEY_MAX_CHALLENGERS: Final = "promo.max_concurrent_challengers"
KEY_CI_LEVEL: Final = "promo.ci_level"
KEY_REQUIRE_APPROVAL: Final = "promo.require_user_approval"

NOT_REQUIRED: Final = "NOT_REQUIRED"
"""The LR-25 waiver of a criterion (a member of ``noworse_metrics`` or ``min_improvement``)."""
MEMBER_REQUIRED: Final = "REQUIRED"
"""A member of ``noworse_metrics`` that is in the set: its veto is graded."""

NOWORSE_MEMBER_KEYS: Final = (
    KEY_NOWORSE_DRAWDOWN,
    KEY_NOWORSE_TAIL_CVAR,
    KEY_NOWORSE_FEE_SLIPPAGE_DRAG,
    KEY_NOWORSE_STABILITY,
    KEY_NOWORSE_REGIME_ROBUSTNESS,
)
"""The member keys of the no-worse veto in LR 8.3 order (the order of the veto rows)."""
NOWORSE_MEMBERS: Final = tuple(
    key.removeprefix(f"{KEY_NOWORSE_MARGIN}.") for key in NOWORSE_MEMBER_KEYS
)
"""The member names, spelt as the LR-32 register of ``promo_pin`` spells them."""

POLICY_KEYS: Final = (
    KEY_NOWORSE_MARGIN,
    *NOWORSE_MEMBER_KEYS,
    KEY_MIN_IMPROVEMENT,
    KEY_TAIL_Q,
    KEY_MAX_CHALLENGERS,
    KEY_CI_LEVEL,
    KEY_REQUIRE_APPROVAL,
)
"""The closed set of policy keys this kernel consumes, in reading order. None has a default."""

_CTX: Final = Context(
    prec=34, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Overflow]
)
_EXACT: Final = Context(
    prec=4096,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact, Rounded],
)
"""Exact or refused: a sum or product that does not fit 4096 digits exactly raises."""
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)


class GateRefusal(StrEnum):
    """Why an input was refused. Nothing is promoted on a refusal."""

    POLICY_INCOMPLETE = "SYS.POLICY_INCOMPLETE"
    INPUT = "INPUT"
    EMPTY = "EMPTY"
    QUANTILE = "QUANTILE"
    ALPHA = "ALPHA"
    CAP = "CAP"
    NEGATIVE_E = "NEGATIVE_E"
    INEXACT = "INEXACT"


class PromoGateError(ValueError):
    """A fixed refusal: its code and, for a policy key, the key. No input value is included."""

    __slots__ = ("code", "key")

    def __init__(self, code: GateRefusal, key: str | None = None) -> None:
        self.code = code
        self.key = key
        where = "" if key is None else f" ({key})"
        super().__init__(f"promotion gate refused: {code.value}{where}")


def _refuse(code: GateRefusal, key: str | None = None) -> NoReturn:
    raise PromoGateError(code, key)


def _is_number(value: object) -> bool:
    return type(value) is Decimal and value.is_finite()


def _is_open_unit(value: object) -> bool:
    return type(value) is Decimal and value.is_finite() and _ZERO < value < _ONE


def _plus(left: Decimal, right: Decimal, key: str | None = None) -> Decimal:
    """``left + right`` exactly, or the refusal ``INEXACT`` (for a policy key: its own code)."""
    try:
        return _EXACT.add(left, right)
    except DecimalException:
        _refuse(GateRefusal.INEXACT if key is None else GateRefusal.POLICY_INCOMPLETE, key)


def _times(left: Decimal, right: Decimal) -> Decimal:
    """``left * right`` exactly, or the refusal ``INEXACT``."""
    try:
        return _EXACT.multiply(left, right)
    except DecimalException:
        _refuse(GateRefusal.INEXACT)


# --- the policy ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PromoPolicy:
    """The owner's promotion policy, complete or not built at all.

    The five ``*_required`` switches are the members of ``noworse_metrics`` in
    ``NOWORSE_MEMBER_KEYS`` order: True for ``REQUIRED`` (the veto is graded), False for
    ``NOT_REQUIRED`` (its row is waived). ``min_improvement`` is None when the paired primary is
    waived with ``NOT_REQUIRED``.
    """

    noworse_margin: Decimal
    drawdown_required: bool
    tail_cvar_required: bool
    fee_slippage_drag_required: bool
    stability_required: bool
    regime_robustness_required: bool
    min_improvement: Decimal | None
    tail_q: Decimal
    max_concurrent_challengers: int
    ci_level: Decimal
    require_user_approval: bool

    def __post_init__(self) -> None:
        if not (_is_number(self.noworse_margin) and self.noworse_margin >= _ZERO):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_NOWORSE_MARGIN)
        for key, required in zip(NOWORSE_MEMBER_KEYS, self.members_required, strict=True):
            if type(required) is not bool:
                _refuse(GateRefusal.POLICY_INCOMPLETE, key)
        improvement = self.min_improvement
        if improvement is not None and not _is_number(improvement):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_MIN_IMPROVEMENT)
        if not _is_open_unit(self.tail_q):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_TAIL_Q)
        count = self.max_concurrent_challengers
        if type(count) is not int or count < 1:
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_MAX_CHALLENGERS)
        if not _is_open_unit(self.ci_level):
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_CI_LEVEL)
        if type(self.require_user_approval) is not bool:
            _refuse(GateRefusal.POLICY_INCOMPLETE, KEY_REQUIRE_APPROVAL)
        _plus(_ONE, self.ci_level.copy_negate(), KEY_CI_LEVEL)

    @property
    def alpha(self) -> Decimal:
        """The e-BH level: exactly ``1 - promo.ci_level``."""
        return _plus(_ONE, self.ci_level.copy_negate(), KEY_CI_LEVEL)

    @property
    def members_required(self) -> tuple[bool, bool, bool, bool, bool]:
        """The member switches in ``NOWORSE_MEMBER_KEYS`` order (True: ``REQUIRED``)."""
        return (
            self.drawdown_required,
            self.tail_cvar_required,
            self.fee_slippage_drag_required,
            self.stability_required,
            self.regime_robustness_required,
        )

    @property
    def waived_vetoes(self) -> frozenset["Criterion"]:
        """The veto criteria whose member the policy waives with ``NOT_REQUIRED``."""
        return frozenset(
            criterion
            for (criterion, _), required in zip(_VETOES, self.members_required, strict=True)
            if not required
        )


def _policy_number(values: Mapping[str, object], key: str) -> Decimal:
    value = values.get(key)
    if type(value) is not Decimal:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _policy_criterion(values: Mapping[str, object], key: str) -> Decimal | None:
    """A waivable number: None for ``NOT_REQUIRED``, else as ``_policy_number``."""
    value = values.get(key)
    if type(value) is str and value == NOT_REQUIRED:
        return None
    return _policy_number(values, key)


def _policy_member(values: Mapping[str, object], key: str) -> bool:
    """A member of ``noworse_metrics``: True for ``REQUIRED``, False for ``NOT_REQUIRED``."""
    value = values.get(key)
    if type(value) is not str or value not in {MEMBER_REQUIRED, NOT_REQUIRED}:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value == MEMBER_REQUIRED


def _policy_count(values: Mapping[str, object], key: str) -> int:
    value = values.get(key)
    if type(value) is not int:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def _policy_switch(values: Mapping[str, object], key: str) -> bool:
    value = values.get(key)
    if type(value) is not bool:
        _refuse(GateRefusal.POLICY_INCOMPLETE, key)
    return value


def policy_from_values(values: Mapping[str, object]) -> PromoPolicy:
    """The policy of ``values``, or ``SYS.POLICY_INCOMPLETE`` naming the first bad key.

    The keys are read in ``POLICY_KEYS`` order (keyword arguments are evaluated left to right).
    """
    return PromoPolicy(
        noworse_margin=_policy_number(values, KEY_NOWORSE_MARGIN),
        drawdown_required=_policy_member(values, KEY_NOWORSE_DRAWDOWN),
        tail_cvar_required=_policy_member(values, KEY_NOWORSE_TAIL_CVAR),
        fee_slippage_drag_required=_policy_member(values, KEY_NOWORSE_FEE_SLIPPAGE_DRAG),
        stability_required=_policy_member(values, KEY_NOWORSE_STABILITY),
        regime_robustness_required=_policy_member(values, KEY_NOWORSE_REGIME_ROBUSTNESS),
        min_improvement=_policy_criterion(values, KEY_MIN_IMPROVEMENT),
        tail_q=_policy_number(values, KEY_TAIL_Q),
        max_concurrent_challengers=_policy_count(values, KEY_MAX_CHALLENGERS),
        ci_level=_policy_number(values, KEY_CI_LEVEL),
        require_user_approval=_policy_switch(values, KEY_REQUIRE_APPROVAL),
    )


# --- tail risk ----------------------------------------------------------------------------------


def cvar_r(net_r: Sequence[Decimal], q: Decimal) -> Decimal:
    """Mean of the worst ``ceil(q * n)`` outcomes of ``net_r``, as a loss magnitude.

    The count and the tail sum are exact; the mean is their quotient at precision 34.
    """
    if not _is_open_unit(q):
        _refuse(GateRefusal.QUANTILE)
    count = len(net_r)
    if count == 0:
        _refuse(GateRefusal.EMPTY)
    if not all(_is_number(value) for value in net_r):
        _refuse(GateRefusal.INPUT)
    worst = int(_times(q, Decimal(count)).to_integral_value(rounding=ROUND_CEILING))
    total = _ZERO
    for value in sorted(net_r)[:worst]:
        total = _plus(total, value)
    return _CTX.divide(total, Decimal(worst)).copy_negate()


def tail_cvar(policy: PromoPolicy, net_r: Sequence[Decimal]) -> Decimal:
    """``cvar_r`` at the policy's ``promo.tail_q``."""
    return cvar_r(net_r, policy.tail_q)


# --- criteria -----------------------------------------------------------------------------------


class Criterion(StrEnum):
    """The named criterion rows of a verdict."""

    EVIDENCE_PRESENT = "evidence_present"
    EVIDENCE_ADMISSIBLE = "evidence_admissible"
    EVIDENCE_AFTER_DEMOTION = "evidence_after_demotion"
    DRAWDOWN = "drawdown_noworse"
    CVAR = "cvar_noworse"
    COST_DRAG = "cost_drag_noworse"
    STABILITY = "stability_noworse"
    REGIME_ROBUSTNESS = "regime_robustness_noworse"
    PAIRED_PRIMARY = "paired_primary"
    E_BH = "e_bh_selected"
    LOSS_EVENT_INACTIVE = "loss_event_inactive"


class RowOutcome(StrEnum):
    """What became of one criterion."""

    PASSED = "PASSED"
    FAILED = "FAILED"
    NOT_APPLIED = "NOT_APPLIED"


@dataclass(frozen=True, slots=True)
class CriterionRow:
    """One criterion: its outcome, the challenger's value and the bound it was held to.

    ``waived`` records that the policy waived the criterion with ``NOT_REQUIRED`` (LR-25); such a
    row is NOT_APPLIED and has no bound.
    """

    criterion: Criterion
    outcome: RowOutcome
    observed: Decimal | None = None
    bound: Decimal | None = None
    waived: bool = False


def _graded(
    criterion: Criterion, *, ok: bool, observed: Decimal | None = None, bound: Decimal | None = None
) -> CriterionRow:
    return CriterionRow(criterion, RowOutcome.PASSED if ok else RowOutcome.FAILED, observed, bound)


@dataclass(frozen=True, slots=True)
class NicheMetrics:
    """The M§37 metrics of one version in its niche. ``sharpe`` and ``net_return`` are carried
    for the report only and are never read by a criterion.

    Sign convention: lower is better for ``drawdown``, ``cvar`` and ``cost_drag``. ``drawdown``
    is a non-negative magnitude (a fraction of peak equity lost); a negative one is refused with
    ``INPUT`` and never compared. ``cvar`` (a loss magnitude) and ``cost_drag`` (fees and
    slippage, negative with rebates or price improvement) are signed and accepted either way.
    """

    drawdown: Decimal
    cvar: Decimal
    cost_drag: Decimal
    stability: Decimal
    regime_robustness: Decimal
    sharpe: Decimal | None = None
    net_return: Decimal | None = None

    def __post_init__(self) -> None:
        gated = (
            self.drawdown,
            self.cvar,
            self.cost_drag,
            self.stability,
            self.regime_robustness,
        )
        if not all(_is_number(value) for value in gated):
            _refuse(GateRefusal.INPUT)
        if self.drawdown < _ZERO:
            _refuse(GateRefusal.INPUT)
        for shown in (self.sharpe, self.net_return):
            if shown is not None and not _is_number(shown):
                _refuse(GateRefusal.INPUT)


_VETOES: Final = (
    (Criterion.DRAWDOWN, True),
    (Criterion.CVAR, True),
    (Criterion.COST_DRAG, True),
    (Criterion.STABILITY, False),
    (Criterion.REGIME_ROBUSTNESS, False),
)
"""Each veto criterion and whether a lower value is better, in ``_veto_values`` order, which is
also the ``NOWORSE_MEMBER_KEYS`` order: drawdown, tail_cvar, fee_slippage_drag, stability and
regime_robustness."""
_VETO_CRITERIA: Final = frozenset(criterion for criterion, _ in _VETOES)
_NONE_WAIVED: Final[frozenset[Criterion]] = frozenset()


def _veto_values(metrics: NicheMetrics) -> tuple[Decimal, ...]:
    return (
        metrics.drawdown,
        metrics.cvar,
        metrics.cost_drag,
        metrics.stability,
        metrics.regime_robustness,
    )


def champion_vetoes(
    challenger: NicheMetrics,
    champion: NicheMetrics | None,
    margin: Decimal,
    *,
    waived: frozenset[Criterion] = _NONE_WAIVED,
) -> tuple[CriterionRow, ...]:
    """One row per M§37 veto metric; NOT_APPLIED rows when the niche has no champion.

    A veto criterion in ``waived`` (its member is ``NOT_REQUIRED``) is never graded: its row is
    NOT_APPLIED and marked ``waived``, with or without a champion. Each graded bound is the exact
    number ``champion +/- margin * |champion|`` (or ``INEXACT``).
    """
    if not (_is_number(margin) and margin >= _ZERO):
        _refuse(GateRefusal.INPUT)
    if type(waived) is not frozenset or not all(
        type(criterion) is Criterion and criterion in _VETO_CRITERIA for criterion in waived
    ):
        _refuse(GateRefusal.INPUT)
    observed_values = _veto_values(challenger)
    if champion is None:
        return tuple(
            CriterionRow(criterion, RowOutcome.NOT_APPLIED, observed, waived=criterion in waived)
            for (criterion, _), observed in zip(_VETOES, observed_values, strict=True)
        )
    rows: list[CriterionRow] = []
    for (criterion, lower_is_better), observed, reference in zip(
        _VETOES, observed_values, _veto_values(champion), strict=True
    ):
        if criterion in waived:
            rows.append(CriterionRow(criterion, RowOutcome.NOT_APPLIED, observed, waived=True))
            continue
        slack = _times(margin, reference.copy_abs())
        if lower_is_better:
            bound = _plus(reference, slack)
            ok = observed <= bound
        else:
            bound = _plus(reference, slack.copy_negate())
            ok = observed >= bound
        rows.append(_graded(criterion, ok=ok, observed=observed, bound=bound))
    return tuple(rows)


def paired_primary(
    paired_lcb: Decimal | None, min_improvement: Decimal, *, has_champion: bool
) -> CriterionRow:
    """LR-24 (b): with a champion, the paired lower bound is strictly above the minimum.

    A missing lower bound with a champion fails the row; without a champion it is NOT_APPLIED.
    """
    if not _is_number(min_improvement):
        _refuse(GateRefusal.INPUT)
    if paired_lcb is not None and not _is_number(paired_lcb):
        _refuse(GateRefusal.INPUT)
    if not has_champion:
        return CriterionRow(Criterion.PAIRED_PRIMARY, RowOutcome.NOT_APPLIED, paired_lcb)
    ok = paired_lcb is not None and paired_lcb > min_improvement
    return _graded(Criterion.PAIRED_PRIMARY, ok=ok, observed=paired_lcb, bound=min_improvement)


# --- e-BH ---------------------------------------------------------------------------------------


def e_bh(e_values: Mapping[str, Decimal], alpha: Decimal, cap: int) -> frozenset[str]:
    """The ids e-BH selects at level ``alpha`` among at most ``cap`` e-values."""
    if not _is_open_unit(alpha):
        _refuse(GateRefusal.ALPHA)
    if type(cap) is not int or cap < 1 or len(e_values) > cap:
        _refuse(GateRefusal.CAP)
    for name, value in e_values.items():
        if type(name) is not str or not name or not _is_number(value):
            _refuse(GateRefusal.INPUT)
        if value < _ZERO:
            _refuse(GateRefusal.NEGATIVE_E)
    total = len(e_values)
    ranked = sorted(e_values.items(), key=lambda item: (item[1].copy_negate(), item[0]))
    selected = 0
    for rank, (_, value) in enumerate(ranked, start=1):
        # e_(k) >= K / (alpha * k), written without a division; the product is exact
        if _times(_times(value, alpha), Decimal(rank)) >= total:
            selected = rank
    return frozenset(name for name, _ in ranked[:selected])


# --- the verdict --------------------------------------------------------------------------------


class EvidenceFlag(StrEnum):
    """A mark that makes an evidence row inadmissible for promotion (LR-25)."""

    HYPOTHETICAL = "HYPOTHETICAL"
    LEAKY_REPLAY = "LEAKY_REPLAY"
    QUALITY_FLAGGED = "QUALITY_FLAGGED"


@dataclass(frozen=True, slots=True)
class EvidenceRow:
    """One evidence row: when it was recorded (exchange milliseconds) and its flags."""

    recorded_ms: int
    flags: frozenset[EvidenceFlag] = frozenset()

    def __post_init__(self) -> None:
        if type(self.recorded_ms) is not int or self.recorded_ms < 0:
            _refuse(GateRefusal.INPUT)
        if type(self.flags) is not frozenset:
            _refuse(GateRefusal.INPUT)


@dataclass(frozen=True, slots=True)
class PromotionCase:
    """Everything one evaluation of one challenger is graded on."""

    candidate: str
    challenger: NicheMetrics
    champion: NicheMetrics | None
    paired_lcb: Decimal | None
    e_values: Mapping[str, Decimal]
    evidence: Sequence[EvidenceRow]
    last_demotion_ms: int | None
    loss_event_active: bool
    raises_allocation: bool

    def __post_init__(self) -> None:
        if type(self.candidate) is not str or self.candidate not in self.e_values:
            _refuse(GateRefusal.INPUT)
        if type(self.challenger) is not NicheMetrics:
            _refuse(GateRefusal.INPUT)
        if self.champion is not None and type(self.champion) is not NicheMetrics:
            _refuse(GateRefusal.INPUT)
        demoted = self.last_demotion_ms
        if demoted is not None and (type(demoted) is not int or demoted < 0):
            _refuse(GateRefusal.INPUT)
        if type(self.loss_event_active) is not bool:
            _refuse(GateRefusal.INPUT)
        if type(self.raises_allocation) is not bool:
            _refuse(GateRefusal.INPUT)
        if not all(type(row) is EvidenceRow for row in self.evidence):
            _refuse(GateRefusal.INPUT)


class Verdict(StrEnum):
    """What the evaluation decided."""

    PROMOTE = "PROMOTE"
    AWAIT_APPROVAL = "AWAIT_APPROVAL"
    HOLD = "HOLD"
    REJECT = "REJECT"


class VerdictCode(StrEnum):
    """The kernel's reason for a verdict."""

    CRITERIA_PASSED = "CRITERIA_PASSED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    CRITERIA_FAILED = "CRITERIA_FAILED"
    LOSS_EVENT_ACTIVE = "LOSS_EVENT_ACTIVE"
    EVIDENCE_EMPTY = "EVIDENCE_EMPTY"
    EVIDENCE_INADMISSIBLE = "EVIDENCE_INADMISSIBLE"
    EVIDENCE_PRE_DEMOTION = "EVIDENCE_PRE_DEMOTION"


@dataclass(frozen=True, slots=True)
class PromotionVerdict:
    """The verdict, its code and every criterion row that was graded."""

    verdict: Verdict
    code: VerdictCode
    rows: tuple[CriterionRow, ...]

    @property
    def failed(self) -> tuple[Criterion, ...]:
        """The criteria that failed, in row order."""
        return tuple(row.criterion for row in self.rows if row.outcome is RowOutcome.FAILED)

    @property
    def waived(self) -> tuple[Criterion, ...]:
        """The criteria the policy waived with ``NOT_REQUIRED``, in row order."""
        return tuple(row.criterion for row in self.rows if row.waived)


def _evidence_rows(case: PromotionCase) -> tuple[VerdictCode | None, tuple[CriterionRow, ...]]:
    present = len(case.evidence) > 0
    admissible = all(not row.flags for row in case.evidence)
    demoted = case.last_demotion_ms
    fresh = demoted is None or all(row.recorded_ms > demoted for row in case.evidence)
    rows = (
        _graded(Criterion.EVIDENCE_PRESENT, ok=present),
        _graded(Criterion.EVIDENCE_ADMISSIBLE, ok=admissible),
        _graded(Criterion.EVIDENCE_AFTER_DEMOTION, ok=fresh),
    )
    if not present:
        return VerdictCode.EVIDENCE_EMPTY, rows
    if not admissible:
        return VerdictCode.EVIDENCE_INADMISSIBLE, rows
    if not fresh:
        return VerdictCode.EVIDENCE_PRE_DEMOTION, rows
    return None, rows


def _paired_row(policy: PromoPolicy, case: PromotionCase) -> CriterionRow:
    """The paired primary under ``policy``: NOT_APPLIED and ``waived`` when the policy's
    ``min_improvement`` is ``NOT_REQUIRED`` (the lower bound is still type-checked), else
    ``paired_primary``."""
    if policy.min_improvement is None:
        if case.paired_lcb is not None and not _is_number(case.paired_lcb):
            _refuse(GateRefusal.INPUT)
        return CriterionRow(
            Criterion.PAIRED_PRIMARY, RowOutcome.NOT_APPLIED, case.paired_lcb, waived=True
        )
    return paired_primary(
        case.paired_lcb, policy.min_improvement, has_champion=case.champion is not None
    )


def promotion_verdict(policy: PromoPolicy, case: PromotionCase) -> PromotionVerdict:
    """Grade ``case`` under ``policy``: PROMOTE, AWAIT_APPROVAL, HOLD or REJECT, with its rows.

    Refusals (``PromoGateError``) promote nothing: more e-values than the policy's cap, a
    negative e-value, a malformed input or a bound or product that is not exact (``INEXACT``).
    """
    if type(policy) is not PromoPolicy:
        _refuse(GateRefusal.INPUT)
    if type(case) is not PromotionCase:
        _refuse(GateRefusal.INPUT)
    rejected, evidence = _evidence_rows(case)
    if rejected is not None:
        return PromotionVerdict(Verdict.REJECT, rejected, evidence)
    selected = e_bh(case.e_values, policy.alpha, policy.max_concurrent_challengers)
    criteria = (
        *champion_vetoes(
            case.challenger, case.champion, policy.noworse_margin, waived=policy.waived_vetoes
        ),
        _paired_row(policy, case),
        _graded(
            Criterion.E_BH, ok=case.candidate in selected, observed=case.e_values[case.candidate]
        ),
    )
    held = case.loss_event_active and case.raises_allocation
    rows = (*evidence, *criteria, _graded(Criterion.LOSS_EVENT_INACTIVE, ok=not held))
    if any(row.outcome is RowOutcome.FAILED for row in criteria):
        return PromotionVerdict(Verdict.HOLD, VerdictCode.CRITERIA_FAILED, rows)
    if held:
        return PromotionVerdict(Verdict.HOLD, VerdictCode.LOSS_EVENT_ACTIVE, rows)
    if policy.require_user_approval:
        return PromotionVerdict(Verdict.AWAIT_APPROVAL, VerdictCode.APPROVAL_PENDING, rows)
    return PromotionVerdict(Verdict.PROMOTE, VerdictCode.CRITERIA_PASSED, rows)
